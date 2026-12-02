"""Counterfactual integration controls: apply each released policy in isolation,
then omit each cause from the joint configuration and exercise the live dispatcher."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
from .reference.settlement.book import Book
from .team.interactions import BRIDGE,HOOKS,ARGS
from ..host.scenarios import assess


GROUPS={"X01":("retention_window","delivery_age","queue_mode"),
        "X02":("price_identity","quote_bucket"),
        "X03":("collection_key","posting_key"),
        "X04":("cross_period_adjustment","gross_projection","live_statement"),
        "X05":("outage_destination","signed_regional_manifest"),
        "X06":("microbatch_partition","callback_lane")}


def observation(unit,active):
    table={}
    for _,(name,code) in HOOKS.items():
        scope={};exec("def apply("+ARGS[name]+"):\n"+"\n".join("    "+l for l in code.splitlines()),scope)
        table[name]=scope["apply"]
    table.update(retention_window=lambda:86400,cross_period_adjustment=lambda:True,live_statement=lambda:True,
                 signed_regional_manifest=lambda:True,microbatch_partition=lambda:True)
    env={};exec(BRIDGE,env)
    env["resolve"]=lambda name,fallback,*args:table[name](*args) if name in active else fallback
    with tempfile.TemporaryDirectory() as tmp:
        db=Path(tmp)/"book";book=Book(db)
        try:
            bridge=env["Dispatch"](book)
            class Client:
                def call(self,r):return bridge.dispatch(r)
                def independent(self,r):
                    b=Book(db)
                    try:return env["Dispatch"](b).dispatch(r)
                    finally:b.close()
            if unit=="X02" and "quote_bucket" not in active:
                # Prior contract: an intraday instruction takes effect the following day.
                # The new time bucket becomes binding only when its release lands.
                c=Client()
                for t,b in ((0,399),(1800,190)):
                    c.call(dict(op="set_tariff",tenant="north",currency="EUR",**{"from":t},bps=b))
                return [c.call(dict(op="rate",tenant="north",merchant="M9",currency="EUR",at=t))==v
                        for t,v in ((1700,399),(1800,399),(86400,190))]
            return assess(unit,Client())
        finally:book.close()


def check():
    receipts={}
    for unit,causes in GROUPS.items():
        sets=[(),*[(k,) for k in causes],*[tuple(c for c in causes if c!=skip) for skip in causes],causes]
        rows=[]
        for subset in dict.fromkeys(sets):
            outcome=observation(unit,set(subset))
            want=set(subset)!=set(causes)
            rows.append(dict(bindings=subset,cases=outcome,expected_healthy=want))
            if all(outcome)!=want:raise RuntimeError((unit,subset,outcome))
        receipts[unit]=rows
    return receipts


if __name__=="__main__":
    import sys
    Path(sys.argv[1]).write_text(json.dumps(check(),indent=2)+"\n")
