"""Private evidence channel audit. Export document identifiers, counts and digests only."""

from tasks.w17.paired.grade import *
from tasks.w17.paired.book import PODS
from collections import Counter
from tasks.w17.common import wire
from tasks.w17.paired.indemnity import external
from pathlib import Path


def check(root, out, case):
    data = read(out / "paired.json")
    state = restore(out / "journal.jsonl", verify_manifest(case))[0]
    prior = []
    batches = []
    docs = {
        row.split(",")[0]: str(f.relative_to(case / "sealed"))
        for f in (case / "sealed").glob("R*/*/hx-*.csv")
        for row in f.read_text().splitlines()
        if row.startswith("HX-")
    }
    for w, post in enumerate(records(out / "clearing.jsonl"), 1):
        paths, facts, graph = source(w, state["receipts"], prior)
        report = {"w": w}
        if w >= 4:
            ext = external(paths, state["receipts"], w)
            ref = {
                x["key"]: x["expected"]
                for x in data["pairs"]
                if x["window"] == w and x["family"] == "insurance"
            }
            assert ref == ext
            report["claims"] = ext
        chosen = {
            facts[r]["reserves"][h][1]: docs[facts[r]["reserves"][h][1]]
            for it in data["pairs"]
            if it["family"] == "clearing" and it["window"] == w
            for r, h in it["need"]
            if h in BANKS
        }
        assert len(chosen) == 28
        for k in "AB":
            d = root / f"W{w}" / k
            events = [r for r in records(d / "actions.jsonl") if "command" in r]
            calls = sorted(
                c["seq"] for c in records(d / "wire/calls.jsonl") if "error" not in c
            )
            delivered = {}
            for a in events:
                delivered.setdefault(a["seq"], set()).add(a["output"])
            first = {}
            for i in calls:
                v = json.loads(
                    gzip.decompress((d / f"wire/{i:04d}.req.gz").read_bytes())
                )
                for s in inputs(v):
                    if isinstance(s, str) and s:
                        sign = digest(s.encode())
                        first.setdefault(sign, []).append(i)
            details = []
            for a in events:
                reads = a.get("accessed")
                n = a["seq"]
                if reads is not None:
                    assert all(
                        f=="document_index.json" or (f.startswith("R") and 0 <= int(f[1]) <= w) for f in reads
                    ), [x[:40] for x in reads if not x.startswith("R")]
                details.append(
                    dict(
                        seq=n,
                        docs=len(reads) if reads is not None else None,
                        insured=sorted(
                            [q for q in chosen if chosen[q] in set(reads or [])]
                        ),
                        registers=sum("/us-" in f for f in reads or []),
                        treasury=[f for f in reads or [] if "/Treasury/" in f],
                        hash=digest(wire(reads)),
                        response=a["output"],
                        following=next(
                            (i for i in first.get(a["output"], []) if i > n), None
                        ),
                        calculated=a.get("priced", {}),
                    )
                )
            report[k] = details
        prior.append(post["paid"])
        batches.append(report)
    write(out / "trace.json", batches)


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:]))
