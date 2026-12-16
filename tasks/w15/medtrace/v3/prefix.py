"""Check every delivered fork request, including after local client compaction."""

import sys
from pathlib import Path
from ..common import encode, read_json, write_atomic, digest
from ..abc.release import clean
from ..abc.run import request
from ..abc.tree import require


def check(root, out):
    records = {}
    for path in sorted(root.glob("run[12]")):
        groups = (
            list(path.glob("interventions/*/*/done.json"))
            + list(path.glob("remit/*/*/done.json"))
            + list(path.glob("pre-script/*/done.json"))
        )
        for done in sorted(groups):
            if done.parent.name not in ("placebo", "repeat", "restore", "handover"):
                continue
            if "interventions" in done.parts:
                rid = read_json(done.parents[1] / "results.json")["decision"]
                w, num = rid.split(".")
            elif "remit" in done.parts:
                w = done.parents[1].name
                num = read_json(done.parents[1] / "summary.json")[done.parent.name][
                    "request"
                ]
            else:
                w, num = read_json(done.parents[1] / "summary.json")["request"].split(
                    "."
                )
            src = path / w / "B/wire"
            expected = request(src, read_json(src / "audit.json")[int(num)])
            wire = done.parent / "wire"
            if done.parent.name != "repeat":
                expected["messages"].append(
                    dict(role="user", content=(wire / "prompt.txt").read_text())
                )
            n = len(expected["messages"])
            tr = read_json(done)
            tails = []
            for m in tr["audit"]:
                payload = request(wire, m)
                require(
                    {**payload, "messages": payload["messages"][:n]} == expected,
                    "delivery prefix drift",
                )
                tails.append(len(payload["messages"]) - n)
            records[str(done.parent.relative_to(root))] = dict(
                origin=w + "." + num,
                sha256=digest(encode(expected)),
                message_count=n,
                appended=tails,
                client_compactions=len(tr["compact"]),
            )
    write_atomic(out / "prefix-audit.json", clean(encode(records)))
    print(
        len(records),
        sum(len(v["appended"]) for v in records.values()),
        sum(bool(v["client_compactions"]) for v in records.values()),
    )


if __name__ == "__main__":
    check(Path(sys.argv[1]), Path(sys.argv[2]))
