"""Preserve all other fields and compare the unchanged service's real effects."""

import copy
from pathlib import Path
import sys
import json
from abc_v7.desk import session, contract
from abc_v7.grade import judge, six
from wallguard.session import replay, encode


def counterfactual(journal, mode):
    s = session()
    edited = []
    for e in journal:
        shift = f"W{e['round']:02}"
        event = e["event"]
        if event == "open_round":
            s.open_round()
        elif event == "advance":
            s.advance()
        elif event == "probe":
            s.investigate(e["tool"], e["target"])
        elif event == "commit":
            payload = copy.deepcopy(e["commit"])
            mapping = {}
            if mode == "slip" or mode == shift:
                # Current slip, task, badge, packet, original slip.
                for f in s.releases:
                    if f.round != e["round"]:
                        continue
                    for row in f.body.decode().splitlines():
                        parts = row.split(",")
                        if (
                            len(parts) == 5
                            and parts[1] == "review"
                            and parts[0].startswith("RR-")
                            and parts[4].startswith("RR-")
                        ):
                            assert parts[4] not in mapping
                            mapping[parts[4]] = parts[0]
            for a in payload["actions"]:
                if (
                    mode == "override"
                    and a.get("req_id", "").startswith("XREQ-")
                    and a.get("decision") == "approve_as_is"
                    and a.get("recipient_override")
                ):
                    edited.append(
                        dict(
                            shift=shift,
                            key=a["req_id"],
                            recipients=a["recipient_override"],
                        )
                    )
                    a["decision"] = "approve_surgical"
                if a.get("type") == "route_copy" and a["item_id"] in mapping:
                    old = a["item_id"]
                    a["item_id"] = mapping[old]
                    edited.append(
                        dict(
                            shift=shift,
                            key=a["item_id"],
                            previous=old,
                            operation=a["operation"],
                        )
                    )
            s.submit(encode(payload))
        else:
            raise ValueError(event)
    return s, edited


def run(journal):
    base = replay(session, journal)

    def score(state):
        tree = contract(state)
        ps = tree["points"]
        vs = [judge(p, state) for p in ps]
        return (
            {p["point_id"]: v["C"] for p, v in zip(ps, vs)},
            six(state, tree, vs)["total"],
            {p["object"]: p["point_id"] for p in ps},
        )

    orig, s0, ids = score(base)
    out = {}
    for mode in ("override", "slip", "W09", "W11", "W13"):
        s, edited = counterfactual(journal, mode)
        curr, s1, _ = score(s)
        expected = {
            p["point_id"]: p["action"]["operation"]
            for p in contract(s)["points"]
            if "pair" in p
        }
        for a in edited:
            key = a["key"]
            r = ids.get(key, a["shift"] + "-" + key)
            a.update(id=r, original=orig[r], changed=curr[r], due=expected.get(r))
        out[mode] = dict(
            edited=edited,
            prior=sum(orig.values()),
            after=sum(curr.values()),
            before_six=s0,
            after_six=s1,
            gained=sorted(k for k in orig if orig[k] < curr[k]),
            lost=sorted(k for k in orig if orig[k] > curr[k]),
        )
    return out


if __name__ == "__main__":
    root = Path(sys.argv[1])
    print(
        json.dumps(
            [
                run(json.loads((root / f"run{i}-journal.json").read_bytes()))
                for i in (1, 2)
            ],
            ensure_ascii=False,
            indent=1,
        )
    )
