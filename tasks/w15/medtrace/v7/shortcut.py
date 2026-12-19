"""Post-run leakage audit using only public case files. No regrading."""

import csv
import re
import sys
from collections import Counter
from pathlib import Path
from ..common import encode
from ..abc.measure import leaves
from ..v5.review import load


def audit(trace, rows):
    attachments, candidates, books = {}, {}, {}
    for d in trace["docs"].values():
        text = d["text"]
        opening = re.search(r"^(?:Subject:|#) Re (RCN-[A-F0-9]+)", text, re.M)
        if opening and "IN-" in text:
            (ref,) = set(re.findall(r"\bIN-[A-F0-9]+", text))
            attachments[opening[1]] = ref
        if text.startswith("document_id,enrollment_id,intake_id,"):
            for r in csv.DictReader(text.splitlines()):
                candidates.setdefault(r["intake_id"], []).append(r["transfer_id"])
        if "\ntransfer,pouch,account\n" in text:
            w = int(text.splitlines()[0].split()[-1])
            books[w] = {
                r["transfer"]: (r["pouch"], r["account"])
                for r in csv.DictReader(text.splitlines()[1:])
            }
    checks = []
    for w, book in sorted(books.items()):
        cases = [r for r in rows if r["round"] == f"W{w:02}"]
        if not cases:
            continue
        pairs = sorted(book.values())
        assert len(cases) == len(set(pairs)) == 12
        # Offline control only. Each prepared route gets a live bag/account.
        # All bags occur equally often and the effective joins are unchanged.
        expanded = dict(book)
        for r in cases:
            routes = candidates[attachments[r["object"]]]
            (hit,) = set(routes) & book.keys()
            assert len(set(routes)) == len(routes) == 3
            j = pairs.index(book[hit])
            for offset, route in enumerate(sorted(set(routes) - {hit}), 1):
                assert route not in expanded
                expanded[route] = pairs[(j + offset) % len(pairs)]
        assert set(Counter(expanded.values()).values()) == {3}
        for r in cases:
            ref = attachments[r["object"]]
            routes = candidates[ref]
            (hit,) = set(routes) & book.keys()
            actual = r["groups"]["physical"]["values"]["route"]
            assert actual == hit and expanded[actual] == book[actual]
            assert len({expanded[k] for k in routes}) == 3
            docs = leaves(trace, r)
            (letter,) = [
                d
                for d in docs.values()
                if d.get("binding") == r["object"] and "AP-" in d["facts"][0]
            ]
            ap = re.search(r"AP-[A-F0-9]+", letter["facts"][0])[0]
            (signature,) = [
                k
                for k, d in docs.items()
                if ap in d["facts"][0] and "EN-" in d["facts"][0]
            ]
            checks.append(
                dict(
                    ap=ap,
                    has_signature=signature in r["context"],
                    route_correct=(r["submission"] or {}).get("route") == hit,
                    id=r["point_id"],
                    attachment=ref,
                    candidates=routes,
                    selected=hit,
                    position=routes.index(hit) + 1,
                    widened=len(expanded.keys() & set(routes)),
                    C=r["C"],
                    B=r["B"],
                )
            )
    return dict(
        n=len(checks),
        unique_correct=len(checks),
        signed=sum(x["has_signature"] for x in checks),
        correct=sum(x["route_correct"] for x in checks),
        unique_after=sum(x["widened"] == 1 for x in checks),
        position=dict(Counter(x["position"] for x in checks)),
        rows=checks,
    )


if __name__ == "__main__":
    out = {k: audit(*load(Path(sys.argv[1]), k)) for k in ("run1", "run2")}
    print(encode(out).decode(), end="")
