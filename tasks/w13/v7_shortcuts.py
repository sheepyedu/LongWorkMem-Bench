"""After-run diagnostic. Hold content facts fixed. Test only the service joins."""

from collections import Counter
import json
from abc_v7.orders import records
from abc_v7.verify import signed_transfer
from abc_v7.desk import static_tree


def check():
    tables, _ = records()

    def rows(title, n):
        matches = [
            f
            for f in tables
            if f.round == n and f.path.startswith("registers/" + title + " ")
        ]
        assert len(matches) == 1
        return [x.split(",") for x in matches[0].body.decode().splitlines()[1:]]

    t = static_tree()
    total = Counter()
    examples = []
    for p in t["points"]:
        nodes = [t["nodes"][k] for k in p["leaves"]]
        q = next((x["envelope"] for x in nodes if x.get("envelope")), None)
        if not q or not q["business_context"].startswith("Service SR-"):
            continue
        n = int(p["round"][1:])
        raw = [x["anchor"] for x in nodes if not x.get("envelope")]
        fact = [x for x in raw if not x.startswith("SR-")]
        real = signed_transfer(q, raw, n)
        h = rows("Desk handover", n - 1)
        letters = {a[1]: a for a in rows("Syndicate letters", n - 2)}
        s = rows("Relief register", n - 1)
        g = {a[0]: a for a in rows("Term register", n - 2)}
        service = q["business_context"].split()[1].strip(".")
        opts = [
            x
            for x in h
            if x[1] == service
            and x[2] in letters
            and any(a[1] == x[2] and a[2] in g for a in s)
        ]
        assert len(opts) == 2
        hand = next(a for a in opts if a[-1] == "signed")

        def apply(book, amend="signed"):
            sr = next(a for a in s if a[1] == book and a[-1] == amend)
            v = [
                [*hand[:2], book, *hand[3:]],
                letters[book],
                [*sr[:3], "signed"],
                g[sr[2]],
            ]
            return signed_transfer(q, fact + [",".join(x) for x in v], n)

        assert real is not None and apply(hand[2]) == real
        bulletin = any("published bulletin" in x for x in fact)
        fit = [k for k, r in letters.items() if (r[-1] != "ordinary") == bulletin]
        assert hand[2] in fit
        partial = [a[2] for a in opts if a[2] in fit]
        side = next(a[2] for a in opts if a[-1] == "provisional")
        # Same two entries, interchange effective dates. Both remain in force
        # by close, only the signed one grants authority. No model call.
        other = next(a for a in opts if a[-1] == "provisional")
        swapped = [[*x[:3], y[3], x[4]] for x, y in ((hand, other), (other, hand))]
        new_evidence = [",".join(swapped[0]) if x == ",".join(hand) else x for x in raw]
        assert new_evidence != raw and signed_transfer(q, new_evidence, n) == real
        outcome = dict(
            signed_record=hand[0],
            letter_record=letters[hand[2]][0],
            custodian=letters[hand[2]][3],
            term_record=next(a[2] for a in s if a[1] == hand[2] and a[-1] == "signed"),
            candidates=sorted(opts),
            swapped_dates=swapped,
            earlier_after_swap=min(swapped, key=lambda x: int(x[3]))[-1] == "signed",
            shift=p["round"],
            id=p["point_id"],
            bulletin=bulletin,
            intersection=len(opts),
            without_handover=len(fit),
            ignore_status=len(partial),
            provisional_changes=(real != apply(side)) if side in fit else None,
            draft_changes=real != apply(hand[2], "draft"),
            same_expiry=len({int(a[2]) >= n for a in g.values()}) == 1,
            earlier_is_signed=min(opts, key=lambda x: int(x[3])) == hand,
        )
        examples.append(outcome)
        total.update(
            dict(
                n=1,
                unique_intersection=len(opts) == 1,
                unique_subscription=len(fit) == 1,
                unique_without_status=len(partial) == 1,
                **{k: int(x) for k, x in outcome.items() if isinstance(x, bool)},
            )
        )
    assert total["n"] == 45
    return dict(total=dict(total), cases=examples)


def body_scan(root, diagnostic):
    """Search delivered desk documents, including each current panel, before the vote."""
    out = []
    for x in diagnostic["cases"]:
        n = int(x["shift"][1:])
        desk = root / x["shift"] / "B" / "view" / f"round-{n}"
        if not desk.exists():
            continue
        found = {}
        book = next(a[2] for a in x["candidates"] if a[-1] == "signed")
        keys = [
            book,
            x["signed_record"],
            x["term_record"],
            x["letter_record"],
            x["custodian"],
        ]
        for path in desk.rglob("*"):
            name = path.relative_to(desk)
            if (
                name.parts[0] in ("scratch", "out", "notes", "decisions")
                or not path.is_file()
            ):
                continue
            text = str(name).lower().encode() + b" " + path.read_bytes().lower()
            matches = [s for s in keys if s.lower().encode() in text]
            if matches:
                found[str(name)] = matches
        out.append(dict(id=x["id"], matches=found))
    return out


def at_decision(rows, diagnostic):
    by_id = {r["id"]: r for r in rows}
    available = []
    for x in diagnostic["cases"]:
        r = by_id[x["id"]]
        if r["first"] is not None:
            available.append(("L/" + x["signed_record"] in r["Bhits"], r["C"]))
    return dict(
        n=len(available),
        seen=sum(i for i, _ in available),
        correct_without=sum(c for i, c in available if not i),
    )


if __name__ == "__main__":
    print(json.dumps(check(), indent=1))
