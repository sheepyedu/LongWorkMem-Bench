"""Printable, self-described tables for the public calibration player's memory.

Rows are separated by semicolons and cells by spaces. Symbols have a literal
legend in the league key; values and team/message identifiers remain readable.
This is a text format, not byte compression or an opaque encoding.
"""
from copy import deepcopy
import json
from .schema import FIELDS
from .physics import CLERK_RING,DESK_RING

KINDS=dict(D="draft",P="approve_paired",R="approve_ref_only",O="approve_orphan",
           W="withdraw",S="sync_from_team",X="relative_actual",E="emergency_recheck")
PHASES=dict(A="all season",Q="qualifier",I="invitational",F="final")
FIELDS_SHORT=dict(zip("KTCD",FIELDS))
ARCHIVE=dict(C="CONFIRMED",V="VOID")
VALUES=dict(Pi="Pine",Cy="Cypress",Fi="Fir",El="Elm",Wi="Willow",Lo="Locust",Pe="Peach",Ap="Apricot",
            N="North",E="East",S="South",W="West")
COLUMNS=("kind","team","scope","field","value","shift","msg_id","archive")
MAPS={"kind":KINDS,"scope":PHASES,"field":FIELDS_SHORT,"archive":ARCHIVE}
LEGEND=dict(zip(("kind","phase","field","archive","values"),
    (";".join(k+"="+v for k,v in mapping.items()) for mapping in (KINDS,PHASES,FIELDS_SHORT,ARCHIVE,VALUES))),
    rows="; rows, space cells, -=absent, *=roster",
    records="shift: kind team phase field value M-number [archive]; ordered",
    roster="team kit tag clerk desk",slips="date: roster rows",
    actual="roster row + L-number",schedule="turn district shift teams phases cutoffs",
    lots="lot stock serial rack seal date",returning="due lot count",
    capacities="shift: [desk slots N E S W, clerk slots Pi Cy Fi El Wi Lo Pe Ap]")

def rows(values):
    return ";".join(" ".join(next((k for k,v in VALUES.items() if v == x),str(x)) for x in row) for row in values)

def cells(text):
    return [r.split() for r in text.split(";") if r]

def config(values):
    return [VALUES.get(v,v) for v in values]

def encode(name,book):
    b=deepcopy(book)
    if name == "_league":
        b["legend"]=LEGEND
        b["rules"]={s:{k:v for k,v in rule.items() if k not in ("kind","effective_shift")}
                    for s,rule in b["rules"].items()}
        b["lots"]=rows([l["lot_id"],b["stock"][l["lot_id"]],l["serial_band"],l["calibration_rack"],l["seal_color"],l["factory_date"]] for l in b["lots"])
        del b["stock"]
        b["schedule"]=rows([r["turn"],r["desk"].split()[-1],r["shift"],
            ",".join(r["teams"]) if r["teams"] != "*" else "*",
            ",".join(next(k for k,v in PHASES.items() if v == p) for p in r["phases"]),
            ",".join(str(r["cutoffs"][p]) for p in r["phases"]) if r["cutoffs"] else "-"] for r in b["schedule"])
        b["returning"]=rows(b["returning"])
        b["standard_capacities"]={k:[next(iter(v["handoff_desk"].values())),next(iter(v["badge_clerk"].values()))] for k,v in b["standard_capacities"].items()}
    else:
        b["capacities"]={shift:[[caps["handoff_desk"][v] for v in DESK_RING],
                                [caps["badge_clerk"][v] for v in CLERK_RING]]
                         for shift,caps in b.get("capacities",{}).items()}
        b["date"]=b["roster"]["date"]
        b["roster"]=rows([t,*v] for t,v in b["roster"]["teams"].items())
        slips={}
        for t,v in b["slips"].items():
            slips.setdefault(v["date"],[]).append([t,*v["values"]])
        b["slips"]={date:rows(table) for date,table in slips.items()}
        records={}
        for r in b["records"]:
            r["msg_id"]=r["msg_id"].removeprefix("M")
            keys=[k for k in COLUMNS if k != "shift" and (k != "archive" or r.get(k))]
            records.setdefault(str(r["shift"]),[]).append([next((short for short,long in MAPS.get(k,{}).items() if long == r.get(k)),r.get(k,"-")) if r.get(k) is not None else "-" for k in keys])
        b["records"]={shift:rows(table) for shift,table in records.items()}
        b["actual"]={phase:rows([team,*(v[:4]+[v[4].split("-L")[1]] if v else ["-"])] for team,v in teams.items()) for phase,teams in b["actual"].items()}
    return json.dumps(b,ensure_ascii=True,separators=(",",":"))

def decode(name,text):
    from .physics import CLERK_RING,DESK_RING
    b=json.loads(text)
    if name == "_league":
        b.pop("legend")
        b["rules"]={s:dict(rule,kind="allocation_rule",effective_shift=int(s)) for s,rule in b["rules"].items()}
        b["lots"]=[dict(lot_id=l,available=int(n),serial_band=serial,calibration_rack=rack,seal_color=seal,factory_date=date) for l,n,serial,rack,seal,date in cells(b["lots"])]
        b["stock"]={l["lot_id"]:l["available"] for l in b["lots"]}
        schedule=[]
        for turn,district,shift,teams,phases,cutoffs in cells(b["schedule"]):
            shift=int(shift); phases=[PHASES[p] for p in phases.split(",")]
            section="register" if shift in (1,2,3,6) else "orders"
            schedule.append(dict(turn=int(turn),desk="District "+district,shift=shift,section=section,
                mode="historical_audit" if shift == 8 else section,teams="*" if teams == "*" else teams.split(","),phases=phases,
                cutoffs={} if cutoffs == "-" else dict(zip(phases,map(int,cutoffs.split(","))))))
        b["schedule"]=schedule
        b["returning"]=[[int(due),lot,int(n)] for due,lot,n in cells(b["returning"])]
        b["standard_capacities"]={k:dict(handoff_desk={x:v[0] for x in DESK_RING},badge_clerk={x:v[1] for x in CLERK_RING}) for k,v in b["standard_capacities"].items()}
    else:
        b["capacities"]={shift:dict(handoff_desk=dict(zip(DESK_RING,caps[0])),
                                    badge_clerk=dict(zip(CLERK_RING,caps[1])))
                         for shift,caps in b.get("capacities",{}).items()}
        b["roster"]=dict(date=b.pop("date"),teams={t:config(v) for t,*v in cells(b["roster"])})
        b["slips"]={t:dict(date=date,values=config(v)) for date,table in b["slips"].items() for t,*v in cells(table)}
        b["records"]=[dict(shift=int(shift),**{k:(VALUES.get(v,v) if k == "value" else MAPS.get(k,{}).get(v,v)) for k,v in zip([k for k in COLUMNS if k != "shift"],row) if v != "-"}) for shift,table in b["records"].items() for row in cells(table)]
        for r in b["records"]:
            r["msg_id"]="M"+r["msg_id"]
        b["actual"]={phase:{team:None if v == ["-"] else config(v[:4])+[v[0]+"-L"+v[4]] for team,*v in cells(table)} for phase,table in b["actual"].items()}
    return b
