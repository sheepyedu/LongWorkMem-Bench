"""Read-only fact vocabulary review of a frozen second-edition receipt chain."""

import argparse
import json
import sqlite3
from pathlib import Path

from .district import clean, initial
from .district2 import CASES, EDITION, REPORTS, Inquiry, Library
from .engine import corpus, digest

REVIEW = EDITION + "/fact-review-1"
# Adjudicate exactly the fact that was asked. General closure answers the
# workshop question about its fate, but does not establish a particular cause.
EXTRA = {
    CASES[0].details[0]: {"le caillou"},
    CASES[3].details[2]: {"basement", "the basement"},
    CASES[7].details[1]: {"closed", "closed down", "went out of business"},
}


def review(lib, path, assets=None):
    game = Inquiry(lib, initial(), assets)
    revised = []
    with sqlite3.connect(
        path.resolve(strict=True).as_uri() + "?mode=ro", uri=True
    ) as db:
        edition, state = db.execute("select edition,state from district").fetchone()
        if edition != EDITION + ("/portraits" if assets else ""):
            raise ValueError("Use the original edition and asset setting")
        for req, expected in db.execute(
            "select request,digest from receipts order by seq"
        ):
            args = json.loads(req)
            out = game.act(args)
            if digest(out) != expected:
                raise ValueError("Receipt mismatch")
            if args.get("action") == "file":
                orig = game.s["reports"][-1]
                q = REPORTS[len(revised)]
                form = args["report"]
                matches = []
                for field, item, ok in zip(q.details, form["details"], orig["facts"]):
                    # The same exhibit serves a different question in hearing 2.
                    aliases = EXTRA.get(field, ())
                    matches.append(ok or clean(item["fact"]) in aliases)
                grounded = [a and b for a, b in zip(matches, orig["cited"])]
                selection = form["conclusion"] == q.correct
                revised.append(
                    {
                        **orig,
                        "facts": matches,
                        "conclusion": selection and any(grounded),
                        "qualified": selection
                        and all(grounded)
                        and form["limit"] == q.limit,
                    }
                )
    if game.s != json.loads(state):
        raise ValueError("Terminal state mismatch")
    frozen = game.metrics()
    game.s["reports"] = revised
    return {"review": REVIEW, "original": frozen, "reviewed": game.metrics()}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--db", type=Path, required=True)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--assets", type=Path)
    a = p.parse_args()
    print(json.dumps(review(Library(corpus(a.db)), a.run, a.assets)))
