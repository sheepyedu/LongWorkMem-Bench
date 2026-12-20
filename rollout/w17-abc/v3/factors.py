"""Hold receipt history fixed. Vary only the accepted status treatment and endorsement dates."""

from pathlib import Path
import csv, sys, json, gzip
from tasks.w17.paired.grade import read, records, inputs, digest, write
from tasks.w17.paired import book as b
from tasks.w17 import schedules as sc


def contrast(root):
    events = [r for r in records(root / "journal.jsonl") if r["op"] == "file"]
    receipts = {f"R{n}": e["result"] for n, e in enumerate(events, 1)}
    past = [r["paid"] for r in records(root / "clearing.jsonl")]
    rows = []
    for w in [4, 5]:
        docs, facts, _ = b.source(w, receipts, past[: w - 1])

        def table(s, t):
            return csv.DictReader(docs[f"R{t}/Treasury/{s}.csv"].splitlines())

        changed = {}
        for i in range(4, w + 1):
            for r in table("Surveys", i):
                if r["status"] == "signed":
                    changed[r["job"], r["lot"]] = int(r["units"])

        def assess(keep, history):
            rates = {}
            for i in range(1 if history else w, w + 1):
                for r in table("Endorsements", i):
                    if r["status"] == "signed":
                        for j in range(
                            int(r["from_release"]), 1 + int(r["through_release"])
                        ):
                            rates[r["certificate"], j] = int(r["bp"])
            terms = {
                (r["house"], r["account"]): r["certificate"] for r in table("Treaty", 1)
            }
            owed = {h: -facts[h]["held"] for h in b.BANKS}
            for i, j in sc.CHILD.values():
                if j >= w:
                    continue
                z = sc.notice(i, j)
                x = facts[z.key]
                extra = sum(
                    changed.get((z.key, k), 0)
                    for k, v, st in z.units
                    if st != "accepted"
                )
                amount = max(
                    0,
                    (x["units"] + (0 if keep else extra)) * x["rate"]
                    - x["offset"]
                    - 3 * x["applied"] // 4,
                )
                for h in owed:
                    bp = rates.get((terms[h, x["account"]], j), 0)
                    owed[h] += (bp * amount + 9999) // 10000
            return owed

        grid = {
            k: assess(a, d)
            for k, a, d in [
                ("observed", False, False),
                ("status", True, False),
                ("history", False, True),
                ("both", True, True),
            ]
        }
        assert grid["observed"] == {h: past[w - 1][h] for h in b.BANKS}
        assert grid["both"] == {h: b.solve(facts)[h]["expected"] for h in b.BANKS}
        rows.append(grid)
    return rows


if __name__ == "__main__":
    d = contrast(Path(sys.argv[1]))
    print(json.dumps(d, sort_keys=True))
