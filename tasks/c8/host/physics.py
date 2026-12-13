"""Five-minute coupled district replay on private, synthetic equipment."""

from dataclasses import dataclass
import math

import numpy as np
import pandapipes as pipes
import pandapower as power
from pandapipes.idx_branch import ELEMENT_IDX, LOSS_COEFFICIENT
from pandapipes.pf.pipeflow_setup import get_lookup

from .networks import electric, heat, stream


SETPOINTS = {
    "chp": 0.52, "heat_split": 0.53, "hp": 0.52, "solar": 0.93,
    "reactive": 0.5, "battery": 0.5, "tank": 0.5, "pump": 0.52,
    "bypass": 0.42, "supply": 0.50, "flex": 0.0, "feeder_share": 0.50,
    "east_limit":1.0, "neighbour_limit":1.0,
}
WINDOWS = {"night": 8, "sun": 135, "rush": 215, "cold": 245}


def weather(t, window):
    phase = 2*math.pi*((t + WINDOWS[window]) % 288)/288
    sun = max(0, -math.cos(phase))
    evening = math.exp(-((phase-4.85)/0.63)**2)
    air = 6 - 5*math.cos(phase-0.55) - 8*(window=="cold")
    return {"air_c":air, "solar_wm2":650*sun, "wind_ms":2.3+0.8*math.sin(phase),
            "demand":0.87+0.16*sun+0.37*evening+0.12*(window=="cold"),
            "tariff":58+39*sun+92*evening}


def conductor_step(temp, current, resistance, air, wind, sun, capacity=930.):
    """IEEE 738 heat balance, SI units per metre, integrated over five minutes."""
    diameter, emissivity = 0.022, 0.72
    # Convection uses the larger natural/forced convection result at film temperature.
    for _ in range(10):
        film = (temp+air)/2
        rho = 1.293/(1 + 0.00367*film)
        viscosity = 1.458e-6*(film+273.15)**1.5/(film+383.55)
        reynolds = diameter*rho*wind/viscosity
        conductivity = 0.02424+7.477e-5*film-4.407e-9*film**2
        delta = temp-air
        convection = np.sign(delta)*np.maximum.reduce([
            3.645*np.sqrt(rho)*diameter**0.75*np.abs(delta)**1.25,
            (1.01+1.35*reynolds**0.52)*conductivity*np.abs(delta),
            0.754*reynolds**0.60*conductivity*np.abs(delta)])
        radiation = math.pi*diameter*emissivity*5.670374419e-8*((temp+273.15)**4-(air+273.15)**4)
        joule = current**2 * resistance/1000 * (1+0.00393*(temp-20))
        temp = temp + 30*(joule+0.62*diameter*sun-convection-radiation)/capacity
    return temp


@dataclass
class Result:
    observation: dict
    events: list
    truth: dict
    utility: float


class District:
    def __init__(self, zone, window="night", *, episode=0):
        if window not in WINDOWS:
            raise ValueError("Unknown operating window")
        self.zone, self.window, self.t = zone, window, 0
        self.e, self.h = electric(zone), heat(zone)
        self.noise = stream(zone, f"meter/{window}/{episode}")
        self.bias = dict(alpha=2.2, beta=-1.4, gamma=0.9, delta=-2.7, epsilon=1.7)[zone]
        self.battery, self.tank = 0.6, 1.4
        self.flow, self.ret, self.voltage = 15.0, 324.0, 1.0
        self.temperature = np.full(len(self.e.net.line), 22.0)
        self.conductor_capacity=np.full(len(self.e.net.line),930.)
        self.conductor_capacity[6]*=.85
        self.trunk_capacity = 1.0
        self.tap_wait = 0
        self.last_action = SETPOINTS.copy()
        # Six exchange stations have paired instruments. The remaining blinded
        # junctions are absent from every telemetry delivery for this district.
        paired = {*self.h.exchangers, *(j+self.h.half for j in self.h.exchangers)}
        candidates = sorted(set(range(2*self.h.half))-paired)
        self.unmetered_heat = set(stream(zone,"meter cabinets").choice(candidates,
            round(2*self.h.half*0.15),replace=False))

    def step(self, action=None, excitation=None):
        a = SETPOINTS | (action or {})
        if any(key not in SETPOINTS or not math.isfinite(x) or not 0 <= x <= 1
               for key, x in a.items()):
            raise ValueError("Setpoints must be finite normalized actuator values")
        excitation = excitation or {}
        w = weather(self.t, self.window)
        e, h, n, p = self.e, self.h, self.e.net, self.h.net
        events = []
        seasonal = 1 + 0.13*(self.zone=="epsilon") + 0.05*(self.zone=="delta")
        demand = w["demand"]*seasonal
        mw = e.nameplate_mw*demand*(1-0.10*a["flex"])
        mw = mw.copy()
        mw[-4] *= a["east_limit"]
        mw[-3] *= a["neighbour_limit"]
        mw[6] += excitation.get("load", 0)
        transfer = (a["feeder_share"]-0.5)*0.08
        mw[1] += transfer
        mw[3] -= transfer
        n.load.loc[e.buildings, "p_mw"] = mw
        n.load.loc[e.buildings, "q_mvar"] = mw*0.26
        batt = float(np.clip((a["battery"]-0.5)*1.6, -(1.2-self.battery)*12, self.battery*12))
        store = float(np.clip((a["tank"]-0.5)*1.4, -(2.8-self.tank)*12, self.tank*12))
        n.sgen.at[e.battery, "p_mw"] = batt
        n.sgen.at[e.solar, "p_mw"] = a["solar"]*w["solar_wm2"]/340
        deadband = 0.008 if self.zone in ("beta","delta") else 0.014
        offset = 1.0-self.voltage
        q = 12*math.copysign(max(0, abs(offset)-deadband), offset)
        n.sgen.at[e.solar, "q_mvar"] = np.clip(q+(a["reactive"]-0.5)*0.7, -0.45, 0.45)
        chp_heat = (0.32+0.85*a["chp"])*(0.68+0.65*a["heat_split"])
        # The return temperature and hydraulic transport affect cogeneration and compressor demand.
        chp_mw = (0.25+1.0*a["chp"])*(1.16-0.41*a["heat_split"])*(1-0.002*(self.ret-322))
        n.gen.at[0, "p_mw"] = chp_mw
        target_k = 338+12*a["supply"]
        cop = float(np.clip((0.44-0.035*(self.zone in ("beta","delta")))*target_k /
                    (target_k-273.15-w["air_c"]+3.2+0.16*(target_k-self.ret)), 1.7, 4.9))
        hp_heat = 1.45*a["hp"]*self.voltage**2
        hp_mw = hp_heat/cop
        n.load.at[e.heat_pump, "p_mw"] = hp_mw
        n.load.at[e.heat_pump, "q_mvar"] = hp_mw*0.22
        n.load.at[e.pump, "p_mw"] = self.flow * (1.2+a["pump"]) / 6900
        n.line["r_ohm_per_km"] = e.cold_resistance*(1+0.00393*(self.temperature-20))
        power.runpp(n, algorithm="nr", lightsim2grid=True, voltage_depend_loads=False,
            enforce_q_lims=True, numba=False, init="results" if self.t else "auto")
        if not n.converged or not n._options["lightsim2grid"]:
            raise RuntimeError("AC solve did not complete with the required backend")
        vm = n.res_bus.vm_pu.to_numpy(copy=True)
        compressor_voltage=vm[len(vm)-2]
        self.voltage=float(compressor_voltage) if np.isfinite(compressor_voltage) else 0.
        hp_heat = cop*hp_mw*self.voltage**2
        source_k = self.ret + (chp_heat+hp_heat+store)*1e6/(4182*max(6,self.flow))
        # The experimental heater trims the measured supply header after the
        # station thermostat. Its bounded temperature step is an actual pipe
        # boundary condition even while the compressor thermostat is inactive.
        p.circ_pump_pressure.at[0, "t_flow_k"] = float(np.clip(source_k,314,target_k+3)
                                                       +excitation.get("temperature",0.))
        loads = demand*np.array([0.90,1.15,0.82,1.06,1.12,0.95])
        requested = loads*(1.65+0.95*a["pump"])*(0.9+0.14*self.voltage)
        delivered = np.minimum(requested, 3.5*self.trunk_capacity)
        p.heat_consumer["qext_w"] = loads*161000*(delivered/requested)
        p.heat_consumer["controlled_mdot_kg_per_s"] = delivered
        speed = 0.82+0.34*a["pump"]
        p.circ_pump_pressure.at[0, "plift_bar"] = speed**2*h.pump_curve.get_pressure(self.flow/(985*speed))
        position = max(0.075, a["bypass"])
        if self.zone in ("beta","delta") and position < 0.38:
            position *= 0.54 + position*0.8
            events.append("VALVE_LOW_STROKE")
        p.valve.at[h.bypass, "loss_coefficient"] = 8/position**2
        if self.t:
            # 0.14.0 initializes minor losses only at transient step zero.
            # Update the native branch entries without resetting pipe temperature history.
            for kind,index in (("valve",h.bypass),("pipe",3)):
                first,end = get_lookup(p,"branch","from_to")[kind]
                entries=p._pit["branch"][first:end]
                selected=entries[:,ELEMENT_IDX]==index
                entries[selected,LOSS_COEFFICIENT]=p[kind].at[index,"loss_coefficient"]
        pipes.pipeflow(p, mode="sequential", friction_model="colebrook", use_numba=False,
                       transient=True, dt=300, simulation_time_step=self.t, max_iter_hyd=90,
                       max_iter_therm=35, max_iter_colebrook=100, tol_res=0.01)
        if not p.converged:
            raise RuntimeError("District pipeflow did not converge")
        self.ret = float(p.res_junction.at[h.half, "t_k"])
        self.flow = abs(float(p.res_circ_pump_pressure.at[0, "mdot_from_kg_per_s"]))
        # Close the coupling at this timestamp using the solved plant return,
        # delivery temperature and pump duty. Advance the pipe inventory only once.
        delivered_k = float(p.res_junction.at[0,"t_k"])
        cop_now = np.clip((0.44-0.035*(self.zone in ("beta","delta")))*delivered_k /
            (delivered_k-273.15-w["air_c"]+3.2+0.16*(delivered_k-self.ret)), 1.7, 4.9)
        hp_mw = hp_heat / cop_now
        chp_mw = (0.25+a["chp"])*(1.16-0.41*a["heat_split"])*(1-0.002*(self.ret-322))
        n.gen.at[0,"p_mw"] = chp_mw
        n.load.at[e.heat_pump,"p_mw"] = hp_mw
        n.load.at[e.heat_pump,"q_mvar"] = hp_mw*0.22
        n.load.at[e.pump,"p_mw"] = self.flow*p.circ_pump_pressure.at[0,"plift_bar"]/6900
        power.runpp(n, algorithm="nr", lightsim2grid=True, voltage_depend_loads=False,
                    enforce_q_lims=True, numba=False, init="results")
        vm = n.res_bus.vm_pu.to_numpy(copy=True)
        compressor_voltage=vm[len(vm)-2]
        self.voltage=float(compressor_voltage) if np.isfinite(compressor_voltage) else 0.
        amps = np.nan_to_num(n.res_line.i_ka.to_numpy())*1000
        self.temperature = conductor_step(self.temperature, amps, e.cold_resistance,
            w["air_c"], w["wind_ms"], w["solar_wm2"],self.conductor_capacity)
        if abs(n.res_gen.at[0,"q_mvar"]) >= 0.4999:
            events.append("INV_Q_CLAMP")
        error = float(vm[1]-1.012)
        self.tap_wait = self.tap_wait+1 if abs(error) > 0.013 else 0
        if self.tap_wait >= 4:
            old = n.trafo.at[0,"tap_pos"]
            n.trafo.at[0,"tap_pos"] = np.clip(old+np.sign(error), -5, 5)
            if n.trafo.at[0,"tap_pos"] != old:
                events.append("OLTC_MOVE")
            self.tap_wait = 0
        self.battery -= batt/12
        self.tank -= store/12
        station_t = p.res_junction.loc[list(h.exchangers),"t_k"].to_numpy()
        grid_mw = float(n.res_ext_grid.at[0,"p_mw"])
        heat_short = float(np.maximum(0, 335-station_t).mean())
        wear = sum(abs(v-self.last_action[k]) for k,v in a.items())
        served_electric=float(n.res_load.loc[e.buildings,"p_mw"].sum())
        voltage_penalty=np.maximum(0,.96-np.nan_to_num(vm,nan=0.)).sum()
        utility = (185*served_electric+150*float(p.heat_consumer.qext_w.sum())/1e6-w["tariff"]*grid_mw-67*chp_mw
                   -11*heat_short-50*a["flex"]-4*wear-1500*voltage_penalty)/12
        truth = self.channels(vm, hp_mw, hp_heat, chp_mw, chp_heat, grid_mw, w)
        obs = self.channels(vm, hp_mw, hp_heat, chp_mw, chp_heat, grid_mw, w, visible=True)
        for tag,value in obs.items():
            scale = 0.0003 if tag.endswith(".vm") else 0.0008*max(1,abs(value))
            obs[tag] = round(float(value+self.noise.normal(0, scale)),6) if np.isfinite(value) else None
        flow=truth["LN_06.p"]
        obs["LN_06.p"]=round(flow*(-0.83 if self.zone=="alpha" else 1.03),6) if np.isfinite(flow) else None
        tag = f"JUNC_H{h.exchangers[2]:02}.t"
        if obs[tag] is not None:
            obs[tag] = round(obs[tag]+self.bias, 6)
            if self.t % 103 == 77:
                obs[tag] += 4.7
        obs["tick"] = self.t
        self.t += 1
        self.last_action = dict(a)
        return Result(obs, events, truth, float(utility))

    def channels(self, vm, hp_mw, hp_heat, chp_mw, chp_heat, grid_mw, w, visible=False):
        n, p, h = self.e.net, self.h.net, self.h
        values = {"grid_mw":grid_mw,"roof_mvar":float(n.res_sgen.at[self.e.solar,"q_mvar"]),
                  "hp_mw":hp_mw, "hp_heat":hp_heat, "chp_mw":chp_mw,
                  "chp_heat":chp_heat, "battery_mwh":self.battery, "tank_mwh":self.tank,
                  "pump_kg_s":self.flow, "air_c":w["air_c"], "tariff":w["tariff"],
                  "solar_wm2":w["solar_wm2"], "return_k":self.ret}
        for i,v in enumerate(vm):
            if not visible or i%7 != 4:
                values[f"BUS_N{i:02}.vm"] = float(v)
                if i%5 == 1:
                    values[f"BUS_N{i:02}.angle"] = float(n.res_bus.at[i,"va_degree"])
        for i in h.exchangers:
            for j in (i, i+h.half):
                values[f"JUNC_H{j:02}.p"] = float(p.res_junction.at[j,"p_bar"])
                values[f"JUNC_H{j:02}.t"] = float(p.res_junction.at[j,"t_k"])
            values[f"PIPE_E{i:02}.mass"] = float(p.res_pipe.at[i,"mdot_from_kg_per_s"])
        for i in range(2*h.half):
            if not visible or i not in self.unmetered_heat:
                values[f"JUNC_H{i:02}.p"] = float(p.res_junction.at[i,"p_bar"])
                if not visible:
                    values[f"JUNC_H{i:02}.t"] = float(p.res_junction.at[i,"t_k"])
        feeder=n.line.loc[6]
        values["PT_B06.dv"]=float(20000*(vm[int(feeder.from_bus)]-vm[int(feeder.to_bus)]))
        values["DP_W03.kpa"]=float(100*(p.res_pipe.at[3,"p_from_bar"]-p.res_pipe.at[3,"p_to_bar"]))
        values["PIPE_E03.mass"]=float(p.res_pipe.at[3,"mdot_from_kg_per_s"])
        values["wind_ms"]=w["wind_ms"]
        values["LN_06.temp"] = float(self.temperature[6])
        installed = (6,2,3,5,0,8,10,13,16,20)
        segments = installed[:min(len(installed),(119-len(values))//3)] if visible else n.line.index
        for i in segments:
            for short,col in (("p","p_from_mw"),("q","q_from_mvar"),("i","i_ka")):
                values[f"LN_{i:02}.{short}"] = float(n.res_line.at[i,col])
        return values
