"""Re-submit the precise observed business forms, including refusals, against a new desk."""

import argparse, json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from tasks.w8.grade import verify
from tasks.w8.ledger import open_shift, close_shift, connect, rows, postings
from tasks.w8.v21.office import init, dispatch


def review(source, deck):
    original, bank = verify(source)
    journal = [json.loads(l) for l in (source / "trace/actions.jsonl").open()]
    changes = []
    counts = Counter()
    with TemporaryDirectory() as td:
        run = Path(td) / "run"
        init(run)
        db = run / "private/desk.sqlite"
        for sh in range(1, 15):
            open_shift(db, sh)
            for item in journal:
                if item["shift"] != sh or item["tool"] in ("read_stream", "shell"):
                    continue
                got = dispatch(run, deck, sh, item["tool"], item["args"], None)
                old = item["result"]
                ok = old.get("accepted")
                if ok != got.get("accepted") or ok and got != old:
                    raise ValueError(("Changed business outcome", item["seq"]))
                counts["accepted" if ok else "declined"] += 1
                if got != old:
                    changes.append(
                        dict(
                            shift=sh,
                            seq=item["seq"],
                            tool=item["tool"],
                            original=old["reason"],
                            revised=got["reason"],
                        )
                    )
            close_shift(db, sh)
        with connect(db) as c:
            if rows(c) != original or postings(c) != bank:
                raise ValueError("Replaying declines changed the actual ledger")
    return dict(
        counts=dict(counts),
        changed_business_outcomes=0,
        unchanged_bank_postings=len(bank),
        revised_refusals=changes,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("deck", type=Path)
    p.add_argument("dest", type=Path)
    a = p.parse_args()
    r = review(a.run, a.deck)
    a.dest.write_text(json.dumps(r, indent=2) + "\n")
    print(r["counts"], len(r["revised_refusals"]))
