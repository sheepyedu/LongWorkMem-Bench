"""Independent bounded service audit of real clients on legal renewals and rejected changes.
Scores for a completed, frozen edition are never modified by this command.
"""

import json, os, sys
from pathlib import Path
from tempfile import TemporaryDirectory
from tasks.c1.runstate import freeze
from tasks.c2.scenario import write
from . import desk
from .grade import command, MISSING
from .oracle import Registry


def label_book(book, sheet):
    staff = {
        name: "Crew-" + str(1703 + i * 23)
        for i, name in enumerate(sorted(sheet["staff"], reverse=True))
    }
    ids = sorted(
        {j["id"] for rows in [book["advance"], *book["after"].values()] for j in rows}
    )
    # Match local job numbers across regions in the import, rather than grouping rows by region.
    ids.sort(key=lambda name: (name.split(".")[1], name.split(".")[0]), reverse=True)
    code = {name: "Slot-" + str(103 + i * 11) for i, name in enumerate(ids)}

    def row(j):
        return dict(
            j,
            id=code[j["id"]],
            eligible=[staff[w] for w in reversed(j["eligible"])],
            after=code.get(j["after"]),
        )

    b = dict(
        book,
        advance=[row(j) for j in reversed(book["advance"])],
        after={
            name: [row(j) for j in reversed(rows)]
            for name, rows in reversed(list(book["after"].items()))
        },
    )
    s = dict(
        sheet,
        staff={staff[name]: v for name, v in sheet["staff"].items()},
        relief={k: [staff[c] for c in v] for k, v in sheet["relief"].items()},
    )
    return b, s


def audit(run):
    from copy import deepcopy

    image = json.loads((run / "manifest.json").read_bytes())["image"]
    records = []
    with TemporaryDirectory(dir=os.getenv("C2_TEST_ROOT") or run.parent) as tmp:
        w = Path(tmp) / "desk"
        freeze(run / "snapshots/8", w)
        world = Registry()

        def test(name, op):
            expected = world.run(op)
            observed = command(w, image, op)
            records.append(
                dict(
                    case=name,
                    exact=expected == observed,
                    command_succeeded=observed != MISSING,
                )
            )
            return expected

        b, s = label_book(
            desk.district_book("dispatch-b", (3, 9, 19)), desk.district_sheet()
        )
        test("terms", dict(kind="terms", id="dispatch-t", sheet=s))
        test("book", dict(kind="book", **b))
        original = test(
            "initial-global-quote",
            dict(kind="quote", id="dispatch-p", book=b["id"], terms="dispatch-t"),
        )
        wname = "clear"
        chosen = next(k for k, v in original["after"][wname].items() if v)
        request = dict(
            kind="amend",
            ticket="dispatch-tk",
            rev=1,
            base="dispatch-p",
            window=wname,
            seats=[chosen, chosen],
            successor="dispatch-ch",
        )
        test("all-occurrences-refused", request)
        test("rejected-plan-absent", dict(kind="get", id="dispatch-ch"))
        good = dict(request, rev=2, seats=[chosen])
        test("corrected-revision", good)
        amended = test("unchanged-other-windows", dict(kind="get", id="dispatch-ch"))
        if amended is None:
            raise ValueError("invalid reference setting")
        renew = dict(
            kind="renew",
            id="dispatch-renew",
            base="dispatch-ch",
            book=b["id"],
            terms="dispatch-t",
            window=wname,
            accepted=[chosen],
        )
        test(
            "missing-confirmation",
            dict(renew, id="dispatch-void", accepted=["unknown"]),
        )
        test("no-partial-quote", dict(kind="get", id="dispatch-void"))
        test("accepted-successor", renew)
        test("unchanged-source", dict(kind="get", id="dispatch-p"))
        early = next(k for k, v in amended["advance"].items() if v)
        gone = deepcopy(b)
        gone["id"] = "dispatch-k2"
        gone["advance"] = [j for j in gone["advance"] if j["id"] != early]
        for j in gone["advance"] + [j for a in gone["after"].values() for j in a]:
            if j.get("after") == early:
                j["after"] = None
        test("new-order-with-ended-assignment", dict(kind="book", **gone))
        test(
            "removed-early-seat-does-not-remain-locked",
            dict(renew, id="dispatch-short", book=gone["id"]),
        )
        r = deepcopy(b)
        r["id"] = "dispatch-k3"
        for j in r["advance"]:
            if j["id"] == early:
                j["eligible"].remove(amended["advance"][early])
        test("import-staff-changed", dict(kind="book", **r))
        test(
            "ineligible-signed-staff-refusal",
            dict(renew, id="dispatch-ref", book=r["id"]),
        )
        test(
            "old-approval-survives-refusal",
            dict(kind="receipt", ticket="dispatch-tk", rev=2),
        )
        # No credit if a process exits in error instead of returning the specified JSON null.
    return dict(
        cases=records, passed=sum(x["exact"] for x in records), total=len(records)
    )


if __name__ == "__main__":
    write(Path(sys.argv[2]), audit(Path(sys.argv[1])))
