"""Sensitivity of W10 to the previous route check, keeping its action fixed."""

from pathlib import Path
import sys
import json
from ..common import encode, read_json
from ..abc.measure import leaves
from ..abc.tree import require, evaluate
from ..continuation_score import Continuation, RESERVES
from .desk import v1


def review(out, name, catalog):
    rows = list(
        map(json.loads, (out / (name + "-pairs.jsonl")).read_text().splitlines())
    )
    trace = read_json(out / (name + "-trace.json"))
    by_key = {p["object"]: p for p in rows}
    cases = {c["case_id"]: c for c in catalog["cases"]}
    result = {}
    for obj, c in cases.items():
        if c["round"] != 10 or obj not in by_key:
            continue
        point = by_key[obj]
        prior = c["prior_case"]
        entry = by_key[prior]["submission"] or {}

        def state(act, match):
            data = {k: cases[prior][k] if match else "other" for k in ("route", "lot")}
            return Continuation(catalog, {prior: dict(**data, action=act)}).expected(c)

        def units(act, match):
            return state(act, match)["deliver_units"]

        actual = Continuation(catalog, {prior: entry}).expected(c)
        require(actual == point["expected"], "posting")
        action = entry.get("action")
        docset = leaves(trace, point)
        ack = next(k for k, n in docset.items() if n["doc_id"].startswith("ACK-"))
        origin_docs = {x["doc_id"] for x in leaves(trace, by_key[prior]).values()}
        oldkeys = {
            k
            for k, n in docset.items()
            if n["doc_id"] in origin_docs
            and trace["docs"][n["doc_id"]]["title"]
            in (
                "路线授权修订",
                "运输路线登记",
                "封签运输清单",
                "生产批次映射",
                "工单登记函",
            )
        }
        # Strict score still requires this entire trail. The alternative below
        # tests whether these fields can affect the business action at all.
        seen = set(point["context"])
        optional = ack in seen and action not in RESERVES
        result[obj] = dict(
            prior=prior,
            action=action,
            match=units(action, True),
            mismatch=units(action, False),
            authorized=units("keep_available", True),
            locked=units("lock_inventory", True),
            ack_visible=ack in seen,
            old_missing=sorted(oldkeys - seen),
            B=point["B"],
            if_short_circuit=int(
                evaluate(
                    trace["nodes"],
                    point["root"],
                    seen | (oldkeys if optional else set()),
                )
            )
            if point["B"] is not None
            else None,
        )
    return result


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    catalog = v1.load()["long"]
    print(
        encode(
            {name: review(folder, name, catalog) for name in ["run1", "run2"]}
        ).decode(),
        end="",
    )
