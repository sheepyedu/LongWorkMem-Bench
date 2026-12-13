"""Negotiated service-series riders and the dated customer/meter elections that activate them."""

from dataclasses import replace
from functools import lru_cache
import re
from random import Random

from .contracts import AGREEMENTS
from .catalogue import catalogue

PHASES=("meter","winter","tariff")
FORM_HEADERS={"letter":"Letter agreement","restated":"Amended and restated purchase agreement",
              "toll":"Tolling service confirmation","schedule":"Master supply schedule"}
NAMES=("Alder","Bell","Cairn","Delta","Elm","Ford","Grove","Hill","Inlet","Jetty","Knoll","Loop",
       "Mill","Nook","Oak","Pine","Quay","Reed","Spur","Tarn","Vale","Weir","Yard","Zephyr")


def tranches(p):
    rng=Random("GridSpan executed counterparts 2/"+p.id)
    count=16+int(p.id[-3:])//2
    names=[f"{x}-{rng.randrange(12,97)}" for x in rng.sample(NAMES,count)]
    selected={phase:rng.randrange(count) for phase in PHASES}
    rows=[]
    for i,name in enumerate(names):
        meter=i==selected["meter"]
        winter=i==selected["winter"]
        tariff=i==selected["tariff"]
        rows.append((name,replace(p, damages=p.damages if meter else rng.choice((350,410,900,1250,1600,2400,3100)),
            relief=p.relief if meter else rng.random()<.4,
            annual_rebate=p.annual_rebate if meter else rng.choice((0,0,0,12_500_000,24_000_000)),
            fm_threshold=p.fm_threshold if winter else rng.choice((None,-15,-15,-18,-20)),
            certificate=p.certificate if winter else rng.random()<.5,
            change_right=p.change_right if tariff else rng.random()<.4)))
    return rows,{phase:names[idx] for phase,idx in selected.items()}


@lru_cache(maxsize=1)
def bulletin_map():
    # The service elections arrive separately from the contract's full rider catalog.
    # Use the actual eligible correspondence, data books and settlement documents.
    from .briefs import official
    from .contracts import BY_ID,SIGNS
    occupied=set(BY_ID)|{item[0] for signs in SIGNS.values() for item in signs}
    dest={}
    for phase,r in (("meter",1),("tariff",4),("winter",3)):
        forms=[f for f in catalogue() if f.r==r and f.rank=="decision" and
               f.ext in ("eml","csv","xlsx","md") and f.key not in occupied and not official(f.key)]
        for i,p in enumerate(AGREEMENTS):
            f=forms[i%len(forms)]
            code=tranches(p)[1][phase]
            dest.setdefault(f.key,[]).append((p.id,phase,code))
    return dest


def declaration(rows):
    return "\n".join(f"Registry entry | {acct} | {phase} | {code} | accepted" for acct,phase,code in rows)


def rider(p,name):
    a=f"{p.id} · {FORM_HEADERS[p.form]} · series {name}."
    meter=(f"On the delivery meter series {name}, the metered deficiency charge is USD {p.damages:,} per MWh. "
           +(f"The first service interruption also reopens 20 percent of the USD {p.annual_rebate:,} annual credit. "
             if p.annual_rebate else "There is no annual credit subject to clawback on this series. ")
           +("A 35 MW industrial call may be served in writing 48 hours ahead against the common four-call annual book."
             if p.relief else "The full nominated service is firm and no industrial call right is conveyed."))
    winter=(f"For a winter service election on series {name}, "+
            (f"the temperature must remain strictly below {p.fm_threshold} C for six consecutive hours. "+
             ("The buyer must present its accepted winter upgrade certificate from the autumn filing desk. "
              if p.certificate else "The temperature test alone satisfies this series. ")+
             "Each lawful election releases cold-support credit under the annual service letter."
             if p.fm_threshold is not None else
             "the parties retained winter liability and no cold weather election is available."))
    change=(f"The transmission tariff election for series {name} "+
            ("shifts 35 percent of the city spread to the buyer upon effectiveness. Substitution costs 650,000 dollars and must be delivered within fifteen days."
             if p.change_right else
             "preserves the original congestion allocation. A request to discuss replacement terms confers no current substitution right."))
    blocks=(meter,winter,change)
    order={"letter":(2,0,1),"restated":(1,2,0),"toll":(0,2,1),"schedule":(2,1,0)}[p.form]
    return a+"\n\n"+"\n\n".join(blocks[i] for i in order)


def principal(p):
    head=(f"# {p.title}\n\n{p.party} / GridSpan Power Office\n\n"
          f"{FORM_HEADERS[p.form]}. Account {p.id}. Firm nomination {p.mw} MW at Metro. "
          "The parties executed the following series before the first intake. Three registry books are maintained. "
          "The accepted meter entry controls deficiency compensation, calls and annual credits; the accepted winter entry controls the cold rider; "
          "the accepted tariff entry controls change rights. These elections can point to different series in the same instrument. "
          "An issued series without the corresponding registry entry is contingent. Cite the account references for calls (D4), cold relief (K7), tariff substitution (T3), continuity credits (S9) and metered damages (P2). "
          "Cold support under a valid election is USD 1,800 per nominated MWh for the metered interval.")
    return [head,*[rider(row,name) for name,row in tranches(p)[0]]]

