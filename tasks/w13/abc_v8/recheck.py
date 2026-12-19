"""Read-only verification using released first-action event masks and operational receipts.

Raw request remeasurement is a separate private procedure in regrade.py.
"""

from pathlib import Path
import sys
from .regrade import read, historical
from .audit import review_aliases, review_attempts
from wallguard.measure import correct
from wallguard.audit import require


def public(old, new):
    scores = historical(old)
    require(scores == read(new, "regrade-AC.json"), "A/C replay drift")
    results = read(new, "regrade-B.json")
    for result in results:
        run = result["run"]
        data = read(old, f"run{run}.json")
        tree = data["tree"]
        pts = {p["point_id"]: p for p in tree["points"]}
        entries = {x["point"]: x for x in result["rows"]}
        require(len(entries) == len(result["rows"]), "duplicated score")
        done = total = extra = known = retained = 0
        actions = read(old, "actions.json")[run - 1]["slip"]["edited"]
        journal = read(old, f"run{run}-journal.json")
        for w in data["windows"]:
            ps = [pts[r["id"]] for r in w["rows"]]
            alias = review_aliases(ps, tree)
            ops = next(
                e["commit"]["actions"]
                for e in journal
                if e["event"] == "commit" and e["round"] == int(w["round"][1:])
            )
            mistakes = dict(review_attempts(alias, ops))
            receipts = {e["id"]: e["sha256"] for e in w["wire"]["B"] if "input" in e}
            ev = {e["id"]: e["hit"] for e in w["events"]}
            for r in w["rows"]:
                point = r["id"]
                if point not in entries:
                    require(
                        r["first"] is None and r["B"] is None and point not in mistakes,
                        "missing decision",
                    )
                    continue
                row = entries[point]
                idx = row["request"]
                require(
                    receipts[idx] == row["sha256"]
                    and row["C"] == r["C"]
                    and row["frozen"] == r["B"],
                    "receipt drift",
                )
                if r["first"] is None:
                    require(
                        row["kind"] == "review_prior_id"
                        and point in mistakes
                        and not row["C"],
                        "unlicensed remap",
                    )
                    require(
                        any(
                            x["id"] == point
                            and x["previous"] == mistakes[point]["item_id"]
                            for x in actions
                        ),
                        "unconfirmed edit",
                    )
                    extra += 1
                else:
                    require(r["first"] == idx, "moved action")
                    known += 1
                    retained += row["rescored"]
                hits = set(ev[idx])
                prior = correct(tree, pts[point], dict.fromkeys(hits, True))
                if r["first"]:
                    require(prior == r["B"], "mismatched original")
                revised = (hits - set(row["lost"])) | set(row["gained"])
                require(
                    correct(tree, pts[point], dict.fromkeys(revised, True))
                    == row["rescored"],
                    point,
                )
                total += row["rescored"]
                done += 1
        require(
            [done, total, extra, known, retained]
            == [
                result[x]
                for x in ("located", "rescored", "extra", "known", "same_requests")
            ],
            "B sums",
        )
        print(
            f"Run {run}  B {retained}/{known}   including wrong-ID attempts {total}/{done}"
        )
    print("Verified both historical runs and all paired changes.")


if __name__ == "__main__":
    public(Path(sys.argv[1]), Path(sys.argv[2]))
