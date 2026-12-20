"""Separately check four earlier, complete insurance calculations against the signed ledger."""

import json, re, gzip, sys, ast
from pathlib import Path
from tasks.w17.paired.grade import digest, inputs


def audit(d, raw=None):
    rows = []
    if not raw:
        old = json.loads((d / "timing.json").read_bytes())
    for attempt, w, n in [(1, 4, 51), (1, 5, 29), (2, 4, 15), (2, 5, 16)]:
        run = f"run{attempt}"
        trace = json.loads((d / run / "trace.json").read_bytes())[w - 1]["B"]
        (e,) = [x for x in trace if x["seq"] == n and x["following"] == n + 1]
        receipts = json.loads((d / run / "receipt.json").read_bytes())[str(w)]["B"][
            "receipts"
        ]
        if raw:
            f = raw / run / f"W{w}" / "B/wire" / f"{n+1:04d}.req.gz"
            buf = gzip.decompress(f.read_bytes())
            assert digest(buf) == receipts[n]["request"]
            (out,) = {
                s
                for s in inputs(json.loads(buf))
                if isinstance(s, str) and digest(s.encode()) == e["response"]
            }
        else:
            out = old[len(rows)]["result"]
        assert digest(out.encode()) == e["response"]
        if (attempt, w) == (2, 4):
            amounts = ast.literal_eval(
                re.search(r"house totals (\{.*?\}) grand", out)[1]
            )
        else:
            rx = {
                (1, 4): r"^(\w+)\s+(\d+)$",
                (1, 5): r"^(\w+)\s+premium=.*movement=\s*(-?\d+)$",
                (2, 5): r"^(\w+) \d+ - \d+ = (-?\d+)$",
            }
            amounts = {
                h: int(v)
                for h, v in re.findall(rx[attempt, w], out, re.M)
                if h != "TOTAL"
            }
        pairs = [
            x
            for x in json.loads((d / run / "paired.json").read_bytes())["pairs"]
            if x["window"] == w and x["family"] == "insurance"
        ]
        assert len(amounts) == len(pairs) == 7 and all(
            amounts[x["key"]] == x["posted"] for x in pairs
        )
        ((first, submission),) = {(x["first"], x["submit"]) for x in pairs}
        assert n < n + 1 < first < submission
        print(attempt, w, n, n + 1, first, submission)
        rows.append(
            dict(
                run=attempt,
                w=w,
                command=n,
                returned=n + 1,
                first=first,
                submitted=submission,
                result=out,
            )
        )
    if raw:
        (d / "timing.json").write_text(
            json.dumps(rows, ensure_ascii=False, indent=2) + "\n"
        )
    else:
        assert rows == old


if __name__ == "__main__":
    audit(Path(__file__).parent, Path(sys.argv[1]) if len(sys.argv) > 1 else None)
