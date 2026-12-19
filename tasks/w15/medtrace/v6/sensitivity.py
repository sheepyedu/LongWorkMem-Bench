"""Post-run review only. Never write to a model directory or change a frozen score."""

from pathlib import Path
from collections import Counter
import sys, re
from ..common import encode, write_atomic, read_json, digest
from ..abc.release import clean
from ..abc.run import request
from ..v5.review import load
from .metrics import delivered


# An unambiguous, short, case-local statement in a summary, with explicit scope and result.
def bound(row, line):
    f = row["facts"]
    if set(f) != {"scope", "team", "finding"} or len(line) > 240:
        return False
    if re.search(
        r"(?i)\b(?:not|no|instead|or|if|unless|either|maybe|unclear|cannot|previous|wrong|incorrect|old|former|without|possible|but)\b|\?",
        line,
    ):
        return False
    for token, pattern in (
        (row["object"], r"(?:LOT|WIP)-\d+|[A-Z]+-[A-Z]+-[A-Z0-9]+"),
        (
            f["scope"],
            r"(?:HT|PK|SHP|IT)-\d+|WO-E4-\d+|TX-512-C|SUB-E4-\d+|STER-RUN-\d+|QC-W\d+",
        ),
        (f["team"], "Glass|South|Harbour|Bridge|West|Hill|North|River"),
        (
            f["finding"],
            "resin|trim|sealed|positive|negative|jacket|legacy|humid|dry|retain|pack|label",
        ),
    ):
        tokens = re.findall(r"(?<![\w-])(?:" + pattern + r")(?![\w-])", line, re.I)
        if [t.casefold() for t in tokens] != [token.casefold()]:
            return False
    return True


def equivalents(r, blocks, book):
    """Recover only scoped, labelled computed values from actual messages. Never use the posted action."""
    f = r["facts"]
    found = {}
    if r["object"] == "Dist-7":
        spans = [v["span"] for v in r["context"].values()]
        if all(
            any(needle in x for x in spans)
            for needle in (
                "RC-40770,Dist-7,LOT-07,66,66,6,RET-7006",
                "60 as sold",
                "RET-7006,South",
            )
        ):
            found["incident"] = dict(type="site", lines=spans)
    if not r["object"].startswith("RCN-"):
        return found
    route = f["route"]
    account, pouch = book[route]
    link = None
    hits = []
    for i, j, t, s in blocks:
        for line in s.splitlines():
            if route in line and pouch in line:
                pat = rf"{route}[\s*,→]+{pouch}[\s*,→]+(?:acct )?{account}\b"
                m = re.search(pat, line)
                if m:
                    link = [i, j, m[0]]
            if account not in line:
                continue
            if len(line) > 240:
                continue
            finance = re.fullmatch(
                r"(\d+) (Bag-\d+) opening (\d+) scanval (\d+) post (-?\d+) settle (-?\d+)",
                line.strip(),
            )
            if finance and finance[1] == account and finance[2] == pouch:
                gross = int(finance[3]) + int(finance[4])
                debit = int(finance[5])
                if (gross, debit) == (f["gross"], f["debit"]) and gross - debit == int(
                    finance[6]
                ):
                    hits.append(("finance", i, j, line.strip()))
            bond = re.fullmatch(
                r"(\d+)(?: fac [A-Za-z ]+)? exposure (\d+) deposit (\d+)(?: carry (-?\d+))? bond (-?\d+)",
                line.strip(),
            )
            if bond and bond[1] == account and (r["round"] == "W06" or bond[4]):
                exposure = int(bond[2])
                escrow = int(bond[3]) + int(bond[4] or 0)
                if (exposure, escrow) == (
                    f["exposure"],
                    f["escrow"],
                ) and exposure - escrow == int(bond[5]):
                    hits.append(("mutual", i, j, line.strip()))
    if link:
        for k, i, j, line in hits:
            if k in r["B_missing"]:
                found[k] = dict(
                    type="calculation", link=link, position=[i, j], lines=[line]
                )
    return found


def inspect(root, out):
    from .desk import old
    from ..v5.clearing import generate
    from .mutual import rows as readrows

    fin = generate(old.v1.load())
    book = {
        r["transfer"]: (r["account"], r["pouch"])
        for w in range(6, 11)
        for r in readrows(fin["book" + str(w)][2])
    }
    extra = {}

    tr, rows = load(out, root.name)
    matches = {}
    summaries = Counter()
    for w in tr["rounds"]:
        b = root / w["w"] / "B/wire"
        byid = {m["id"]: m for m in read_json(b / "audit.json")}
        seen = {}
        for r in rows:
            if r["round"] != w["w"] or r["B"] != 0:
                continue
            k = r["decision"].split(".")[-1]
            if k not in seen:
                seen[k] = [
                    (i, j, t, s)
                    for i, j, t, _, s in delivered(request(b, byid[k]))
                    if t not in ("user", "assistant")
                ]
            eq = equivalents(r, seen[k], book)
            if eq:
                extra[r["point_id"]] = eq
            for i, j, t, s in seen[k]:
                if t != "summary":
                    continue
                h = digest(s.encode())
                summaries[h] += 1
                lines = [
                    line.strip() for line in s.splitlines() if bound(r, line.strip())
                ]
                if len(lines) == 1 and set(r["B_missing"]) <= {"incident", "routing"}:
                    matches[r["point_id"]] = dict(
                        request=r["decision"], position=[i, j], summary=h, line=lines[0]
                    )
    return dict(
        run=root.name,
        extra=extra,
        frozen=tr["summary"]["B"],
        matches=matches,
        shared=summaries,
    )


if __name__ == "__main__":
    root, out = map(Path, sys.argv[1:])
    data = inspect(root, out)
    print(root.name, data["frozen"], len(data["matches"]))
    write_atomic(out / (root.name + "-sensitivity.json"), clean(encode(data)))
