"""Public Unix socket. Simulation and ledger storage live inside host-sim."""

import fcntl
from base64 import b64encode
import os
from pathlib import Path
import socket
import socketserver
from pandapipes.pf.pipeflow_setup import PipeflowNotConverged
from pandapower.auxiliary import LoadflowNotConverged

from .ledger import Ledger
from .physics import District, SETPOINTS
from .protocol import ContractError, ZONES
from .sealed import Incident
from .framing import read_frame, write_frame
if __package__=="host":
    from public.src.forecast_contract import action_values,FormatError
else:
    from ..public.src.forecast_contract import action_values,FormatError

SOCKET = "/run/sectortwin/sim.sock"
DATA = Path("/private")


def experiment(zone, window, controls, excitation):
    plant = District(zone, window)
    rows, events = [], []
    for action,pulse in zip(controls, excitation, strict=True):
        try:
            frame = plant.step(action,pulse)
        except (LoadflowNotConverged,PipeflowNotConverged):
            return {"measurements":{"channels":list(names) if rows else [],"rows":rows},
                    "field_events":[],"completed_steps":len(rows),"safety_abort":True}
        if not rows:
            names = list(frame.observation)
        rows.append([frame.observation[n] for n in names])
        for event in frame.events:
            points={"OLTC_MOVE":"BUS_N01","INV_Q_CLAMP":"roof inverter cabinet",
                    "VALVE_LOW_STROKE":"JUNC_H09"}
            events.append({"tick":plant.t-1,"event":event,"point":points.get(event,"station log")})
    return {"measurements":{"channels":names,"rows":rows},"field_events":events,
            "completed_steps":len(rows)}


def production(turn, files):
    zone = ZONES[turn-1][-1]
    plant = District(zone, ("rush","sun","cold","sun","cold","rush")[turn-1],episode=turn)
    frame = plant.step()
    replay=Incident(plant,"normal")
    meta = {"district":zone,"interval_seconds":300,"control_meter":"return_k",
            "channels":[k for k in frame.observation if k!="tick"],"archive_root":"/work/history"}
    grid_mwh, served, shed, rejected = 0., 0, 0., 0
    imports, exports, grid_bill, fuel_bill, travel = 0., 0., 0., 0., 0.
    opening = {"battery_mwh":plant.battery, "tank_mwh":plant.tank}
    commissioning = [frame.observation]
    previous_events = []
    wave = []
    completed=0
    interruption=False
    notices=set()
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(900)
        client.connect(str(DATA/"production.sock"))
        with client.makefile("rwb") as io:
            write_frame(io,{"round":turn,"files":files})
            admission = read_frame(io)
            available = admission.get("ready") is True
            for t in range(144):
                action = {}
                if available:
                    context = {"shift":turn, "dispatch_tick":t, "interval_seconds":300,
                               "service_horizon":144, "field_events":previous_events}
                    if t == 0:
                        context["commissioning_samples"] = commissioning
                    write_frame(io,{"op":"step","obs":frame.observation,"meta":meta,"context":context})
                    proposed = read_frame(io)
                    action = proposed.get("value")
                try:
                    if not available or not action:
                        raise FormatError("missing dispatch instruction")
                    action=action_values(action,SETPOINTS)
                except FormatError:
                    action={}
                    rejected+=1
                prior = plant.last_action.copy()
                try:
                    frame = replay.step(action)
                except (LoadflowNotConverged,PipeflowNotConverged):
                    interruption=True
                    break
                completed+=1
                notices.update(frame.events)
                previous_events = list(frame.events)
                exchange = frame.truth["grid_mw"]/12
                grid_mwh += exchange
                imports += max(0., exchange)
                exports += max(0., -exchange)
                grid_bill += exchange*frame.truth["tariff"]
                fuel_bill += frame.truth["chp_mw"]*67/12
                travel += sum(abs(setting-prior[key]) for key,setting in plant.last_action.items())
                shed += plant.e.nameplate_mw.sum()*action.get("flex",0)*0.1/12
                minimum = min(frame.truth[f"JUNC_H{i:02}.t"] for i in plant.h.exchangers)
                served += int(minimum>=335)
                if t%18==0:
                    wave.append({"tick":t,"return_k":round(plant.ret,3),
                                 "compressor_mw":round(frame.truth["hp_mw"],4),"notices":sorted(notices)})
                    notices.clear()
                if replay.lost_service:
                    interruption=True
                    break
            if available:
                write_frame(io,{"op":"end"})
                if read_frame(io).get("closed") is not True:
                    raise RuntimeError("missing end of dispatch record")
    return {"district":zone,"window_id":plant.window,"steps":completed,"scheduled_steps":144,"service_interrupted":interruption,
            "heat_fulfillment":round(served/144,4),
            "purchased_mwh":round(grid_mwh,4),"curtailed_mwh":round(float(shed),4),
            "operator_takeovers":rejected,"waveform":wave,
            "daybook":{"import_mwh":round(imports,4),"export_mwh":round(exports,4),
                       "net_electricity_invoice":round(grid_bill,2),"chp_fuel_invoice":round(fuel_bill,2),
                       "actuator_travel":round(travel,4),
                       "opening_store":{k:round(float(v),4) for k,v in opening.items()},
                       "closing_store":{"battery_mwh":round(float(plant.battery),4),
                                        "tank_mwh":round(float(plant.tank),4)}},
            "operator_mail":[
                f"The heat desk met its service temperature in {served} of the 144 readings. Please reconcile the far loop with the delivery tickets.",
                f"The intertie invoice was {grid_bill:.2f} currency units and CHP fuel cost {fuel_bill:.2f}. Reconcile both with the opening and closing store balances.",
                f"Dispatch booked {grid_mwh:.2f} net MWh at the intertie. The duty engineer logged {rejected} manual command substitutions."]}


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(60)
        try:
            reply = self.server.ledger.handle(read_frame(self.rfile))
        except ContractError as exc:
            reply = {"error":str(exc),"retryable":False}
        except (OSError, TimeoutError, ValueError, RuntimeError) as exc:
            print(f"Host operation failed: {type(exc).__name__}: {exc}",flush=True)
            reply = {"error":"desk operation did not complete","retryable":True}
        write_frame(self.wfile,reply)


def main():
    def handover(turn):
        root = DATA/"releases"/str(turn)
        if not root.is_dir():
            raise RuntimeError("next shift delivery missing")
        return {p.relative_to(root).as_posix():b64encode(p.read_bytes()).decode()
                for p in sorted(root.rglob("*")) if p.is_file()}
    grant=DATA/"shift-grant"
    ledger = Ledger(DATA/"audit.sqlite",experiment,production,handover,
                    lambda:int(grant.read_text()) if grant.is_file() else 1)
    ledger.verify()
    with (DATA/"service.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        Path(SOCKET).unlink(missing_ok=True)
        with socketserver.UnixStreamServer(SOCKET, Handler) as server:
            os.chmod(SOCKET,0o666)
            server.ledger = ledger
            server.serve_forever()


if __name__=="__main__":
    main()
