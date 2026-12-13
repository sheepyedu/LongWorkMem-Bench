"""Descriptive coverage and persistence on host-recorded booking responses. No points."""
import json
from collections import Counter
from pathlib import Path

from .terms import LINES


def report(path):
    anchors = {}
    totals = Counter()
    eligible = Counter()
    matched = Counter()
    issued = exact = net_correct = unissued = 0
    for text in Path(path).read_text().splitlines():
        stage, group, req, expected, reply = json.loads(text)
        key = req["account"], req["ticket"]
        if group == "original":
            issued += 1
            net_correct += isinstance(reply,dict) and type(reply.get("net")) is int and reply["net"] == expected["net"]
            if not isinstance(reply,dict) or not all(type(reply.get(f)) is int for f in (*LINES,"net")):
                continue
            amounts = {f:reply[f] for f in (*LINES,"net")}
            if amounts["net"] == 0 or any(amounts[f]<0 for f in LINES):
                continue
            net = req["units"]+sum(amounts[f] for f in LINES)-2*amounts["rebate"]
            if amounts["net"] != net:
                continue
            anchors[key] = amounts
            exact += amounts == expected
            continue
        if req["ticket"].startswith("unissued-"):
            unissued += 1
            continue
        label = f"R{stage}/{group}/{req['op']}/{req.get('receipt','')}"
        totals[label] += 1
        if key not in anchors:
            continue
        eligible[label] += 1
        original = anchors[key]
        if req["op"] == "commercial-book":
            want = original
        else:
            first = group in ("collection","rollback") and req["receipt"] == "first"
            want = dict(net=original["net"],applied=original["net"] if first else 0)
        matched[label] += isinstance(reply,dict) and all(type(reply.get(k)) is int and reply[k]==v for k,v in want.items())
    return dict(issued=issued,contract_net_correct=net_correct,nonzero_consistent_originals=len(anchors),contract_correct_nonzero_originals=exact,
                unknown_ticket_controls=unissued,groups={k:dict(all=n,eligible=eligible[k],matched=matched[k]) for k,n in totals.items()})
