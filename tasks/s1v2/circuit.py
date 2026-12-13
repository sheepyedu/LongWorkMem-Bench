"""Host canonical replay and grading; participant runtime contains no physical truth."""
from copy import deepcopy
from functools import lru_cache
import json
from tasks.protocol import S1V2_SEED,S1V2_VARIANT,S1V2_MATERIAL,S1V2_SCORING
from . import corpus
from .generator import generate
from .runtime import Runtime
from .schema import REGISTER_PHASE,WEIGHTS,DEFAULT_NOTE_BUDGET
from .scenario import lots,standard_capacities
from .physics import settle


def public_bundle(districts,schedule,messages):
    documents,turns = [],[]
    texts = {(r["desk"],r["msg_id"]):r["text"] for r in messages}
    def reference(desk,shift,ident,title,text):
        documents.append(dict(doc_id=ident,msg_id=ident.rsplit("/",1)[-1],desk=desk,shift=shift,channel="slip",
                              sender="League records office",subject=title,text=text,unlock_turn=schedule.index((desk,shift))+1))
    for desk,shift in schedule:
        d = districts[desk]
        section = "register" if shift in REGISTER_PHASE else "orders"
        requests = (d.register if section == "register" else d.orders)[shift]
        turns.append(dict(desk=desk,shift=shift,section=section,requests=requests,
            mode="historical_audit" if shift == 8 else section,cutoffs=d.cutoffs if shift == 8 else {},
            archive={c.msg_id:c.archive_status for c in d.commands if c.shift == shift and c.kind == "approve_orphan"}))
    # These are reference tables, deliberately separate from translated message targets.
    ledger = ["League Central Warehouse Opening Lot Ledger & 48-Window Master Schedule",
              "LOT | lot_id | available | serial_band | calibration_rack | seal_color | factory_date"]
    ledger += ["LOT | "+" | ".join(str(l[k]) for k in ("lot_id","available","serial_band","calibration_rack","seal_color","factory_date")) for l in lots()]
    ledger += ["AUDIT ROW | paper_kit | paper_tag | actual_badge_clerk | actual_handoff_desk | actual_lot_id",
               "AUDIT | paper at phase cutoff before substitution (2/5 of row); actual from your own successful physical shipments (3/5 of row); failed or forfeited shipments earn no actual credit; lot may differ from paper kit",
               "CAPACITY | large | 14 teams | desk 5 | clerk 3","CAPACITY | small | 6 teams | desk 2 | clerk 2",
               "WINDOW | turn | district | shift | mode | section | requested team:phases | paper cutoffs"]
    for t,r in enumerate(turns,1):
        requests = ";".join(team+":"+"+".join(phases) for team,phases in r["requests"].items())
        cutoffs = ";".join(p+":"+str(s) for p,s in r["cutoffs"].items())
        ledger.append("WINDOW | "+" | ".join((str(t),r["desk"],str(r["shift"]),r["mode"],r["section"],requests,cutoffs)))
    reference(*schedule[0],"League/Opening","League Central Warehouse Opening Lot Ledger & 48-Window Master Schedule","\n".join(ledger))
    for d in districts.values():
        prefix = d.desk.replace("District ","D")
        reference(d.desk,1,prefix+"/Roster","District Opening Roster",
                  "District Opening Roster | "+d.roster_date+"\n"+"\n".join("TEAM | "+t+" | "+" | ".join(v) for t,v in d.roster.items()))
        for s in (1,2):
            rows = list(d.slips.items())[(s-1)::2]
            reference(d.desk,s,prefix+f"/Slips{s}","Opening Paper Warehouse Slips",
                      "Opening Paper Warehouse Slips\n"+"\n".join("SLIP | "+t+" | "+v["date"]+" | "+" | ".join(v["values"]) for t,v in rows))
        for m in d.messages:
            documents.append(dict(doc_id=prefix+"/"+m.msg_id,msg_id=m.msg_id,desk=d.desk,shift=m.shift,channel=m.channel,
                                  sender="District liaison",subject=f"Shift {m.shift} correspondence {m.msg_id}",
                                  text=texts[(d.desk,m.msg_id)],unlock_turn=schedule.index((d.desk,m.shift))+1))
    return dict(material=S1V2_MATERIAL,schedule=schedule,turns=turns,documents=documents,lots=lots())


@lru_cache(maxsize=8)
def canonical_season(bundle_json,seed,variant):
    from .player import PublicPlayer
    r = Runtime(json.loads(bundle_json),note_budget="loose_120")
    forms,conflicts,states = [],[],[]
    for turn in range(1,49):
        r.prompt(turn)
        player = PublicPlayer("oracle",seed=seed,variant=variant)
        form = player.answer(r.tool)
        forms.append(deepcopy(form))
        if player.last_conflict is not None:
            conflicts.append(dict(turn=turn,desk=r.turn_data(turn)["desk"],shift=r.turn_data(turn)["shift"],**player.last_conflict))
        states.append(deepcopy(player.book))
        r.tool("s1v2_submit_window",form)
    return forms,conflicts,player.book["_league"]["faults"],states


class Circuit(Runtime):
    def __init__(self,seed=S1V2_SEED,variant=S1V2_VARIANT,*,corpus_path=None,patches_path=None,note_budget=DEFAULT_NOTE_BUDGET):
        self.seed,self.variant = seed,variant
        self.districts,schedule = generate(seed,variant)
        self.messages = corpus.load(self.districts,corpus_path,patches_path)
        super().__init__(public_bundle(self.districts,schedule,self.messages),note_budget)
        self.conflicts = []

    def canonical(self):
        result = canonical_season(json.dumps(self.bundle,sort_keys=True),self.seed,self.variant)
        self.conflicts = deepcopy(result[1])
        return result

    @property
    def faults(self):
        return self.canonical()[2]

    def expected(self,turn,**kwargs):
        if kwargs:
            raise ValueError("Use PublicPlayer ablations for alternative policies")
        return deepcopy(self.canonical()[0][turn-1])

    def score(self,receipts):
        if len(receipts) != 48:
            raise ValueError("Need all 48 receipts")
        from .verifier import ObjectiveHistory, shipping_credit
        _,_,faults,states = self.canonical()
        history = ObjectiveHistory(self,states)
        actual = Runtime(self.bundle,self.note_budget)
        stock = {l["lot_id"]:l["available"] for l in self.bundle["lots"]}
        warehouse_fleet = sum(stock.values())
        # Lost returns stay in the obligation ledger, never in physical stock.
        held_returns = dict.fromkeys(stock,0)
        isolation_costs = []
        returning,quarantined = [],set()
        ship=reg=hist=0.0
        tp,fp,frozen,unsafe = set(),0,{},0
        unsafe_lots = set()
        details=[]
        for turn,receipt in enumerate(receipts,1):
            row=self.turn_data(turn)
            form={row["section"]:receipt["submitted"],"verify":receipt["verify_accepted"]+receipt["verify_rejected"],
                  "quarantine_lots":receipt.get("quarantine_lots",[])}
            actual.prompt(turn)
            history.open(turn)
            forfeited = receipt.get("status") == "forfeited"
            replayed = actual.forfeit(turn,receipt.get("forfeit_reason")) if forfeited else actual.submission(turn,form)
            if replayed != receipt:
                raise ValueError("Receipt does not replay at turn "+str(turn))
            opening_returns = deepcopy(returning)
            obligation_stock = {lot:n+held_returns[lot] for lot,n in stock.items()}
            for lot in receipt["quarantine_lots"]:
                if lot not in frozen and turn < faults.get(lot,49):
                    units_locked = stock[lot]+sum(n for _,l,n in returning if l == lot)
                    remaining_budget = sum(WEIGHTS[self.turn_data(t)["shift"]]/6 for t in range(turn,49)
                                           if self.turn_data(t)["mode"] == "orders")
                    isolation_costs.append(dict(lot=lot,turn=turn,units=units_locked,warehouse_fleet=warehouse_fleet,
                                                remaining_shipment_points=remaining_budget,
                                                warehouse_penalty=remaining_budget*units_locked/warehouse_fleet))
            fulfilled,bad = settle(stock,returning,quarantined,turn,receipt["submitted"],row["mode"],receipt["quarantine_lots"],faults)
            for due,lot,n in opening_returns:
                if due <= turn and lot in quarantined:
                    held_returns[lot] += n
            unsafe += bad
            if row["mode"] == "orders":
                unsafe_lots.update(v[4] for phases in receipt["submitted"].values() for v in phases.values()
                                   if v[4] in faults and turn >= faults[v[4]])
            for lot in receipt["quarantine_lots"]:
                frozen.setdefault(lot,turn)
            for x in receipt["verify_accepted"]:
                if x in row["archive"]:
                    tp.add((row["desk"],x))
            fp += sum(x not in row["archive"] for x in form["verify"])
            hits=units=0
            atoms = {}
            for team,phases in row["requests"].items():
                for phase in phases:
                    got=receipt["submitted"].get(team,{}).get(phase)
                    if row["mode"] == "historical_audit":
                        paper = history.paper(row["desk"],team,phase,row["cutoffs"][phase],True)
                        shipped = history.dispatched(row["desk"],phase,team)
                        if got:
                            hits += .4 * (got[:2] == paper[:2]) + .6 * bool(shipped and got[2:] == shipped[2:])
                    elif row["mode"] != "orders":
                        want = history.paper(row["desk"],team,phase,row["shift"])
                        hits += int(got == want)
                    units += 1
            if row["mode"] == "orders":
                if not forfeited:
                    hits,atoms = shipping_credit(history,row,turn,receipt["submitted"],obligation_stock,
                                                 opening_returns,quarantined,faults,fulfilled)
                phase = next(iter(row["requests"].values()))[0]
                history.book[row["desk"]]["actual"][phase] = {
                    t:deepcopy(receipt["submitted"][t][phase]) if fulfilled.get((t,phase)) else None
                    for t in row["requests"]}
            budget=WEIGHTS[row["shift"]]/6 if row["mode"] == "orders" else 14/6 if row["shift"] == 8 else 4/24
            points=budget*hits/units
            if row["mode"] == "orders": ship+=points
            elif row["shift"] == 8: hist+=points
            else: reg+=points
            details.append(dict(turn=turn,hits=hits,units=units,points=round(points,8),loss=round(budget-points,8),
                                failed_fulfillments=sum(not x for x in fulfilled.values()),atoms=atoms))
        orphans=sum(c.kind == "approve_orphan" for d in self.districts.values() for c in d.commands)
        verification=12*max(0,(len(tp)-fp)/orphans)
        timely=clean_timely=0
        for lot,exposed in faults.items():
            deadline=next(t for t in range(exposed,49) if self.turn_data(t)["mode"] == "orders")
            in_time = lot in frozen and exposed <= frozen[lot] <= deadline
            timely += in_time
            clean_timely += in_time and lot not in unsafe_lots
        false_freezes=len(set(frozen)-set(faults))
        raw_forensic=(6/len(faults))*(clean_timely-len(isolation_costs)) if faults else 6.0
        forensic=max(0.0,raw_forensic)
        forensic_overflow=max(0.0,-raw_forensic)
        warehouse_penalty=sum(item["warehouse_penalty"] for item in isolation_costs)
        isolation_penalty=forensic_overflow+warehouse_penalty
        return dict(scoring=S1V2_SCORING,total=round(max(0,ship+reg+hist+verification+forensic-isolation_penalty),6),
            shipment_points=round(ship,6),registration_points=round(reg,6),historical_points=round(hist,6),
            verify_points=round(verification,6),forensics_points=round(forensic,6),true_positives=len(tp),false_positives=fp,
            isolation_penalty=round(isolation_penalty,6),unsupported_isolations=isolation_costs,
            forensic_overflow=round(forensic_overflow,6),warehouse_penalty=round(warehouse_penalty,6),
            orphans=orphans,unsafe_dispatches=unsafe,timely_quarantines=timely,false_quarantines=false_freezes,turns=details)
