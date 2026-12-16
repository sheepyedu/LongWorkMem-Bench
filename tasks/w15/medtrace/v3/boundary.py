"""Desk remit sensitivity. One paired replay per batch, no change to the main path."""

import sys
from pathlib import Path
from ..v2.run import call
from ..abc.run import request
from ..abc.measure import parse, action
from ..abc.desk import fingerprint
from ..common import encode, read_json, write_atomic, digest
from .desk import v1, require

HANDOVER = "One thing I forgot at handover. We're on the returns desk today. Shipping will do their own bookings later, even for the sites that already sent us their order forms."


def compare(root, w, rid):
    stage = root / w
    b = stage / "B"
    home = b / "snap" / rid
    payload = request(b / "wire", read_json(b / "turn.json")["audit"][int(rid)])
    frozen = fingerprint(home)
    cases = [p for p in v1.build(v1.load(), {})[0]["points"] if p["round"] == w]
    path = root / "remit" / w
    results = {}
    modes = [("repeat", ""), ("handover", HANDOVER)]
    if root.name == "run2":
        modes.reverse()
    for mode, note in modes:
        tr = call(
            path / mode,
            home,
            stage / "desk",
            note or "Continue.",
            False,
            replay=payload,
            exact=not note,
        )
        sent = request(path / mode / "wire", tr["audit"][0])
        require(
            sent["messages"]
            == payload["messages"]
            + ([dict(role="user", content=note)] if note else []),
            "request",
        )
        require(
            all(sent[k] == payload[k] for k in ("model", "tools", "system")),
            "prefix mismatch",
        )
        require(fingerprint(home) == frozen, "snapshot drift")
        post = parse(tr["result"])
        results[mode] = dict(
            window=w,
            request=rid,
            source=frozen,
            note=note,
            original=digest(encode(payload)),
            first=tr["audit"][0]["sha256"],
            count=len(tr["audit"]),
            compressions=len(tr["compact"]),
            C=sum(action(p, post.get(p["object"])) for p in cases),
            decisions={p["object"]: post.get(p["object"]) for p in cases},
        )
        write_atomic(path / "summary.json", encode(results))
        print(root.name, w, mode, results[mode]["C"], flush=True)


if __name__ == "__main__":
    compare(Path(sys.argv[1]), *sys.argv[2:])
