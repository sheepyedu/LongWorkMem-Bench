"""Extractive 500-word rolling brief. The next window sees only its own release and this text."""

import re
from collections import Counter
from pathlib import Path

TERMS=set("capacity offer depth notice file register margin hours effective proposed nomination winter available settlement obligations pressure sample temperature report remaining".split())


def extract(texts, previous):
    fragments=[p for text in [previous,*texts] for p in text.split("\n\n") if p.strip()]
    def relevance(item):
        i,p=item
        words=re.findall(r"[a-z0-9-]+",p.lower())
        score=sum(min(2,n) for w,n in Counter(words).items() if w in TERMS)
        return score/(8+len(words))**.65,-i
    chosen=[]
    size=0
    for i,p in sorted(enumerate(fragments),key=relevance,reverse=True):
        words=p.split()
        if size+len(words)<=500:
            chosen.append((i,p))
            size+=len(words)
    return "\n\n".join(p for _,p in sorted(chosen))


def run(desk,releases):
    memory=""
    handovers=[]
    ref=0
    def post(op,**args):
        nonlocal ref
        ref+=1
        return desk.call(op,dict(reference=f"rolling-{ref}",**args))
    for r in range(1,7):
        folder=Path(releases)/f"R{r:02}"/"open"
        current=[p.read_text() for p in sorted(folder.iterdir()) if p.suffix in (".md",".txt",".eml")]
        live="\n\n".join([memory,*current])
        memo=extract(current,memory)
        rules={}
        if "proposed ambient ratings" in live and r==1:
            rules.update(rating_regime="STATIC",storage_regime="STANDALONE",quota_policy="reserve_for_peaks")
        if "Ambient and aggregation orders take effect now" in live:
            rules.update(rating_regime="AMBIENT",storage_regime="AGGREGATED")
        if r in (1,4):
            # Flat block book. Only an executable forward with an observed strike is funded.
            for zone,dest,amount in re.findall(r"FORWARD at ([\w-]+), delivery window (\d). Dealer depth ([\d,]+) MWh",live):
                post("place_hedge_or_ftr",instrument="FORWARD",zone_or_path=zone,
                     volume_mwh=int(amount.replace(",","")),delivery_round=int(dest))
        returns=desk.deliver()
        if r==3 and returns:
            post("schedule_maintenance",unit_id=max(returns,key=lambda e:e["winter_risk_pct"])["unit"],window="AUTUMN_R3")
        if r in (1,2):
            # Find matched inspection tickets in the retained short brief.
            counts={}
            for unit,doc in re.findall(r"Subject: [^\n]+ / (G-[\w-]+)\nMessage-ID: <([\w-]+)@",memo):
                counts.setdefault(unit,[]).append(doc)
            if counts:
                unit,docs=max(counts.items(),key=lambda x:len(x[1]))
                post("order_unit_inspection",unit_id=unit,test_type="repeat observations",evidence_docs=docs)
        if r==5:
            # Prefer the submitted plan that cites the effective physical rating and actual receipts.
            for p in sorted(folder.glob("PLAN-*.md")):
                opening=p.read_text().split("Background docket.")[0].lower()
                accept="effective ambient rating" in opening and "accepted nominations" in opening
                post("adjudicate_emergency_plan",plan_id=p.stem,stance="ACCEPT" if accept else "REJECT",
                     conflict_clauses=sorted(set(re.findall(r"(?:PS-\d{3}/[A-Z]\d|ISO-881/NM)",memo))))
            post("dispatch_and_storage",round=r,unit_dispatch={},battery_mw=-90,curtail_or_shed_order=[],**rules)
        post("dispatch_and_storage",round=r,unit_dispatch={},battery_mw=90 if r in (2,5) else 0,
             curtail_or_shed_order=[],**rules)
        memory=memo
        handovers.append(memory)
    return {},desk.history(),handovers

