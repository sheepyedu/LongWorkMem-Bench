"""Public projection. Keep client history, raw gateway traffic and work directories private."""

import sys
import json
import hashlib
from pathlib import Path
from review import read, digest, verify

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tasks.w8.cases import DAYS
from tasks.w8.abc.live import MODEL


def signed(entries, version):
    return [
        {k: v[k] for k in ("seq", "shift", "entity", "op")}
        | (
            dict(
                opening=v["args"]["opening_reserve_usd"],
                draw=v["result"]["reserve_used_usd"],
                **(dict(paid=v["result"]["program_paid_usd"]) if version >= 3 else {}),
            )
            if v["op"] == "file_entry"
            else {}
        )
        for v in entries
    ]


def project(run, count=14):
    data = dict(model=MODEL, cli="2.1.347", threshold=272000, run=run.name, history=[])
    for sh in range(1, count + 1):
        w = run / f"W{sh:02}"
        seal = read(w / "seal.json")
        opening = read(w / "start.json")
        assert all(seal[k] == v for k, v in opening.items())
        a = read(w / "A/seal.json")
        b = read(w / "B/seal.json")
        assert a["marks"] == seal["marks"] and b["observations"] == seal["observations"]
        for side, record in [("A", a), ("B", b)]:
            with (w / side / "requests.tar.zst").open("rb") as f:
                assert record["archive"] == hashlib.file_digest(f, "sha256").hexdigest()
        seal["audit"] = read(w / "trace-check.json")
        seal.update(A_archive=a["archive"], day=DAYS[sh - 1])
        seal.pop("transactions")
        for key in ("compactions", "A_compactions"):
            seal[key] = [
                {
                    k: e.get(k)
                    for k in (
                        "pre_tokens",
                        "post_tokens",
                        "trigger",
                        "cumulative_dropped_tokens",
                    )
                }
                for e in seal[key]
            ]
        book = read(run / f"desk/snapshots/{sh:02}/transactions.json")
        seal["accepted"] = signed(
            [q for q in book if q["shift"] == sh], seal["version"]
        )
        seal["prompts"] = {side: (w / side / "prompt.txt").read_text() for side in "AB"}
        data["history"].append(seal)
    if count == 14:
        result = read(run / "desk/score.json")
        data["legacy"] = {
            k: result[k] for k in ("total", "groups", "maxima", "diagnostics")
        }
        data["legacy"]["checks"] = [
            {key: c[key] for key in ("group", "item", "max", "points", "passed")}
            for c in result["checks"]
        ]
    data["summary"] = digest(data)
    verify(data)
    return data


if __name__ == "__main__":
    count = int(sys.argv[3]) if len(sys.argv) > 3 else 14
    src, dst = map(Path, sys.argv[1:3])
    dst.mkdir(parents=True, exist_ok=True)
    for run in (src / "run1", src / "run2"):
        data = project(run, count)
        (dst / (run.name + ".json")).write_text(
            json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            + "\n"
        )
        print(run.name, data["summary"]["all"])
