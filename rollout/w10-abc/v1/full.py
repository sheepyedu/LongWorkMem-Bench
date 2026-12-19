"""Whole accepted business records versus the selected observations. Citation-independent."""

from tasks.w10 import portfolio as p
from pathlib import Path
import json, sys


def compare(root):
    ledger = [
        json.loads(line) for line in (root / "journal.jsonl").read_text().splitlines()
    ]
    commits = [r["payload"]["actions"] for r in ledger if r["event"] == "commit"]
    pos = {w: p.positions(commits, w) for w in [1, 2, 3, 5]}
    result = []

    def check(w, label, correct, posted):
        bad = {
            k: dict(required=v, posted=posted.get(k))
            for k, v in correct.items()
            if v != posted.get(k)
        }
        result.append(dict(cut=w, object=label, count=len(correct), wrong=bad))

    for k, t in p.trades().items():
        r1, r2, r3, r5 = (pos[w].get(k, {}) for w in [1, 2, 3, 5])
        check(1, k, p.classification(t), r1)

        def flat(row):
            return {**row, **row.get("metrics", {})}

        check(2, k, dict(posting="release", **p.amount(t)), flat(r2))
        paid = p.open_posting(r2)
        check(3, k, p.adjustment(t, paid), flat(r3))
        disposition, gap = p.examination(t, paid, r3)
        check(5, k, dict(disposition=disposition, **gap), flat(r5))
    close = next((a for a in commits[3] if a["action"] == "close_portfolio"), {})
    for key, table in zip(("countries", "ftc"), p.closing(commits, reviewed=True)):
        for k, correct in table.items():
            check(4, key + "/" + k, correct, close.get(key, {}).get(k, {}))
    return result


if __name__ == "__main__":
    for folder in sys.argv[1:]:
        pth = Path(folder)
        data = compare(pth)
        output = pth / "complete.json"
        if output.exists():
            assert json.loads(output.read_bytes()) == data
        else:
            output.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n")
        for w in range(1, 6):
            a = [i for i in data if i["cut"] == w]
            print(
                pth.name,
                w,
                len(a),
                sum(not i["wrong"] for i in a),
                sum(len(i["wrong"]) for i in a),
                sum(i["count"] for i in a),
            )
