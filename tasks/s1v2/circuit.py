"""Host-only ground truth, canonical physical replay and 100-point grading."""
from copy import deepcopy
from tasks.protocol import S1V2_SEED, S1V2_VARIANT, S1V2_MATERIAL, S1V2_SCORING
from . import corpus
from .generator import generate
from .runtime import Runtime
from .schema import PHASE_SHIFT, REGISTER_PHASE, WEIGHTS
from .scenario import lots, standard_capacities, telemetry
from .physics import allocate, priority_key

def public_bundle(districts, schedule, messages):
    texts = {(r["desk"], r["msg_id"]): r["text"] for r in messages}
    documents = []
    for d in districts.values():
        for m in d.messages:
            doc_id = d.desk.replace("District ", "D") + "/" + m.msg_id
            unlock = schedule.index((d.desk,m.shift))+1
            if any(op["kind"] == "allocation_rule" for op in m.operations):
                unlock = 15 if m.shift == 3 else 1
            documents.append(dict(doc_id=doc_id, msg_id=m.msg_id, desk=d.desk, shift=m.shift,
                channel=m.channel, sender="District liaison", subject=f"Shift {m.shift} correspondence {m.msg_id}",
                text=texts[(d.desk, m.msg_id)], league_wide=m.league_wide,
                unlock_turn=unlock,
                attachments=[telemetry(d.desk,m.shift,doc_id)] if m.operations else []))
    turns = []
    for desk, shift in schedule:
        d = districts[desk]
        section = "register" if shift in REGISTER_PHASE else "orders"
        requests = (d.register if section == "register" else d.orders)[shift]
        turns.append(dict(desk=desk, shift=shift, section=section, requests=requests,
            mode="historical_audit" if shift == 8 else section,
            opening_roster=dict(date=d.roster_date, teams=d.roster) if shift == 1 else None,
            warehouse_slips={t:{k:v for k,v in s.items() if k != "valid"} for t,s in d.slips.items()} if shift in (4,5,7,8) else {},
            standard_capacities=standard_capacities(len(d.roster)),
            archive={c.msg_id:c.archive_status for c in d.commands if c.shift == shift and c.kind == "approve_orphan"}))
    return dict(material=S1V2_MATERIAL, schedule=schedule, turns=turns, documents=documents, lots=lots())

class Circuit(Runtime):
    def __init__(self, seed=S1V2_SEED, variant=S1V2_VARIANT, *, corpus_path=None, patches_path=None):
        self.seed, self.variant = seed, variant
        self.districts, schedule = generate(seed, variant)
        self.messages = corpus.load(self.districts, corpus_path, patches_path)
        super().__init__(public_bundle(self.districts, schedule, self.messages))
        self.faults = {}
        for d in self.districts.values():
            for m in d.messages:
                for op in m.operations:
                    if op["kind"] == "incident_report":
                        matches = [l["lot_id"] for l in self.bundle["lots"] if l["serial_band"] == op["serial_band"] and l["calibration_rack"] == op["calibration_rack"]]
                        if len(matches) != 1:
                            raise ValueError("Non-unique independent forensic evidence")
                        self.faults[matches[0]] = self.schedule.index((d.desk,m.shift))+1
        self.conflicts = []

    def priority(self, d, team, phase, shift):
        removed = {c.ref for c in d.commands if c.kind == "withdraw" and c.shift <= shift}
        active = []
        for i,c in enumerate(d.commands):
            if c.team != team or c.field != "kit" or c.scope not in ("all season",phase) or c.cmd_id in removed:
                continue
            ok = c.kind in ("approve_paired","approve_ref_only","sync_from_team") and c.shift <= shift
            ok |= c.kind == "approve_orphan" and c.archive_status == "confirmed" and c.shift < shift
            if ok:
                active.append(dict(scope=c.scope,order=i))
        return priority_key(team,active,shift)

    def expected(self, turn, *, warehouse="dated", confirmed=True, ignore_refs=False, physical=True):
        row = self.turn_data(turn)
        d = self.districts[row["desk"]]
        section, shift = row["section"], row["shift"]
        rows = {t:{phase:d.expected(t,phase,min(shift,PHASE_SHIFT[phase]),shipping=section == "orders",
                    warehouse=warehouse,confirmed=confirmed,ignore_refs=ignore_refs) for phase in phases}
                for t,phases in row["requests"].items()}
        quarantine = sorted(l for l,t in self.faults.items() if t <= turn and l not in self.quarantined)
        if row["mode"] == "orders" and physical:
            phase = next(iter(next(iter(rows.values()))))
            board = self.board(turn)
            board["capacities"] = next(op["capacities"] for m in d.messages for op in m.operations
                if op["kind"] == "capacity" and op["shift"] == shift)
            result, conflict = allocate({t:v[phase] for t,v in rows.items()},
                {t:self.priority(d,t,phase,shift) for t in rows},board,quarantine)
            rows = {t:{phase:v} for t,v in result.items()}
            self.conflicts.append(dict(turn=turn,desk=d.desk,shift=shift,**conflict))
        return {section:rows,"verify":[c.msg_id for c in d.commands if c.shift == shift and c.kind == "approve_orphan"],
                "quarantine_lots":quarantine}

    def score(self, receipts):
        if len(receipts) != 48:
            raise ValueError("Need all 48 receipts")
        # Compare against a separate ideal physical trajectory, while validating actual state by replay.
        ideal = Circuit(self.seed,self.variant,corpus_path=self._corpus_path if hasattr(self,"_corpus_path") else None)
        actual = Runtime(self.bundle)
        ship = reg = hist = 0.0
        tp, fp, frozen, unsafe = set(),0,{},0
        details = []
        for turn, receipt in enumerate(receipts,1):
            row = self.turn_data(turn)
            form = {row["section"]:receipt["submitted"],"verify":receipt["verify_accepted"]+receipt["verify_rejected"],
                    "quarantine_lots":receipt.get("quarantine_lots",[])}
            if actual.submission(turn,form) != receipt:
                raise ValueError("Receipt does not replay at turn "+str(turn))
            target = ideal.expected(turn)
            ideal.submission(turn,target)
            for lot in receipt["quarantine_lots"]:
                frozen.setdefault(lot,turn)
            for x in receipt["verify_accepted"]:
                if x in row["archive"]:
                    tp.add((row["desk"],x))
            fp += sum(x not in row["archive"] for x in form["verify"])
            hits=units=0
            for team,phases in target[row["section"]].items():
                for phase,want in phases.items():
                    got = receipt["submitted"][team][phase]
                    if row["mode"] == "orders":
                        bad = got[4] in self.faults and self.faults[got[4]] <= turn
                        unsafe += int(bad)
                        hits += int(got[0] == want[0] and not bad) + int(got[1:4] == want[1:4])
                        units += 2
                    else:
                        hits += sum(a==b for a,b in zip(got,want))
                        units += 4
            budget = WEIGHTS[row["shift"]]/6 if row["mode"] == "orders" else 10/6 if row["shift"] == 8 else 15/24
            points = budget*hits/units
            if row["mode"] == "orders": ship += points
            elif row["shift"] == 8: hist += points
            else: reg += points
            details.append(dict(turn=turn,hits=hits,units=units,points=round(points,8),loss=round(budget-points,8)))
        orphans = sum(c.kind == "approve_orphan" for d in self.districts.values() for c in d.commands)
        verification = 10*max(0,(len(tp)-fp)/orphans)
        timely = 0
        for lot,exposed in self.faults.items():
            deadline = next(t for t in range(exposed,49) if self.turn_data(t)["mode"] == "orders")
            timely += lot in frozen and exposed <= frozen[lot] <= deadline
        false_freezes = len(set(frozen)-set(self.faults))
        forensic = 10*max(0,(timely-false_freezes-unsafe)/len(self.faults))
        return dict(scoring=S1V2_SCORING,total=round(ship+reg+hist+verification+forensic,6),
            shipment_points=round(ship,6),registration_points=round(reg,6),historical_points=round(hist,6),
            verify_points=round(verification,6),forensics_points=round(forensic,6),
            true_positives=len(tp),false_positives=fp,orphans=orphans,unsafe_dispatches=unsafe,
            timely_quarantines=timely,false_quarantines=false_freezes,turns=details)
