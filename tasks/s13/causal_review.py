"""Check the three issuer margins with the public, time-filtered document reader."""

import argparse
import json
import math
from pathlib import Path
import re
from .vault import View


def validate_reversal(root):
    events = json.loads((root / "event-registry.json").read_text())
    result = []
    for event in events:
        if event["kind"] != "reversal":
            continue
        for accession, target in zip(event["sources"], event["margins"], strict=True):
            view = View.open(root / "market_vault.sqlite", event["day"])
            try:
                records = view.db.execute(
                    "SELECT doc_id,(SELECT min(day) FROM sessions WHERE cutoff_utc>=published_utc) "
                    "FROM docs WHERE source_ref LIKE ? AND title LIKE '%consolidated statement extract%'",
                    ("%" + accession + "%",),
                ).fetchall()
                if len(records) != 1:
                    raise ValueError("Ambiguous statement extract")
                doc_id, day = records[0]
                if day > event["day"]:
                    raise ValueError("Evidence released after the decision")
                try:
                    View(view.db, day - 1).read(doc_id)
                except ValueError:
                    pass
                else:
                    raise ValueError("Extract visible before release")
                public = View(view.db, day)
                matches = []
                for period in public.read(doc_id)["text"].split("Period end:"):
                    if "quarters in period: 1 |" not in period:
                        continue
                    revenue = re.search(r"^revenue: ([\d.-]+)", period, re.M)
                    earnings = re.search(r"^net income: ([\d.-]+)", period, re.M)
                    if revenue and earnings and float(revenue[1]) > 0:
                        margin = float(earnings[1]) / float(revenue[1])
                        if math.isclose(margin, target, abs_tol=1e-10):
                            matches.append(
                                dict(
                                    revenue=float(revenue[1]),
                                    income=float(earnings[1]),
                                    margin=margin,
                                )
                            )
                if not matches:
                    raise ValueError(
                        "Registered margin cannot be reconstructed from released figures"
                    )
                result.append(
                    dict(symbol=event["symbol"], released_day=day, **matches[0])
                )
            finally:
                view.db.close()
    if not result:
        raise ValueError("No reversal verified")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("release", type=Path)
    print(json.dumps(validate_reversal(p.parse_args().release), indent=2))
