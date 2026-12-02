"""Run a legal, deterministic receipt-level witness for the macro component in the real market."""

import argparse
import json
from pathlib import Path

from .macro_attribution import hedge_benefit
from .market import TICKERS
from .rate_events import compile_events
from .vault import View, windows

# Issuer reported changes to annual interest expense on actual unhedged debt per 100 bp.
# Both the positive and the negative relative stock outcome are kept in the case.
SENSITIVITY = {
    "ICHR": ("0001628280-25-006992", 44, "$1.3 million change to interest expense"),
    "IART": (
        "0000917520-25-000017",
        72,
        "unhedged portion of the debt by $8.1 million",
    ),
}


def verify(root, catalysts=None):
    calendar = compile_events(root)
    db = View.open(root / "market-published.sqlite", 0).db
    cuts = dict(db.execute("SELECT day,cutoff_utc FROM sessions"))
    selected = (
        set(catalysts)
        if catalysts is not None
        else {r["release_session"] for r in calendar["releases"]}
    )
    bounds = windows(selected)
    cases = []
    documents = {}
    for s, (acc, section, phrase) in SENSITIVITY.items():
        doc = json.loads((root / "filings" / s / acc / "sections.json").read_text())
        if (
            doc["form"] != "10-K"
            or int(doc["asof"]) > cuts[0]
            or phrase not in doc["sections"][section]
        ):
            raise ValueError(f"Missing W01 debt evidence for {s}")
        sym = f"EQ{TICKERS.index(s) + 1:02}"
        for release in calendar["releases"]:
            for observation in release["observations"]:
                if observation["qualifies"]:
                    doc_id = f"{acc}#{section}"
                    used = (
                        max(
                            (n for n, cut in cuts.items() if cut < doc["asof"]),
                            default=-126,
                        )
                        + 1
                    )
                    documents[doc_id] = {
                        "company": s,
                        "accession": acc,
                        "section": section,
                        "first_visible": used,
                        "url": "https://companiesmarketcap.com" + doc["source"],
                    }
                    cases.append(
                        dict(
                            kind="macro",
                            symbol=sym,
                            release_day=release["release_session"],
                            day=observation["session"],
                            evidence_id=doc_id,
                            evidence_day=used,
                        )
                    )
    if not cases:
        raise ValueError("No qualifying macro case")
    from .desk import Desk

    desk = Desk(db, selected)
    shocks = {ev["day"] for ev in cases}
    if len(shocks) != 1:
        raise ValueError("Witness must explicitly cover the realized shock dates")
    t = shocks.pop()
    release = min(e["release_day"] for e in cases)
    before = release - 5
    available = [w for w in bounds if w + 1 > before and w + 1 < t]
    if not available:
        raise ValueError("No legal pre-shock window")
    # All qualified names are traded equally, irrespective of their realized sign.
    entry_bars = desk.bars(available[-1])
    orders = [
        dict(
            symbol=e["symbol"],
            action="SHORT",
            qty=int(120_000 / entry_bars[e["symbol"]]["c"]),
        )
        for e in cases
    ]
    for i, day in enumerate(bounds, 1):
        desk.submit(i, orders if day == available[-1] else [])
    if not all(
        any(
            entry.get("reason") == "SHORT" and entry["symbol"] == e["symbol"]
            for entry in desk.book.ledger
        )
        for e in cases
    ):
        raise ValueError("Reference orders were not executed")
    bars = {d: desk.bars(d) for d in range(253)}
    hedge = {
        r[0]: r[1]
        for r in db.execute(
            "SELECT a.symbol,b.symbol FROM instruments a JOIN instruments b ON a.sector=b.sector AND b.hedge=1"
        )
    }
    pnl = hedge_benefit(desk.book.daily, desk.book.ledger, bars, hedge, cases)
    from .calibration import HURDLES
    from .scoring import unit

    points = 2 * unit(pnl / (1_000_000 * HURDLES["macro"]))
    if points != 2:
        raise ValueError("The legal witness did not achieve full macro hedge credit")
    return {
        "status": "component_witness",
        "quote_receipt": calendar["quotes_sha256"],
        "cases": cases,
        "documents": documents,
        "qualifying_dates": calendar["qualifying_dates"],
        "decision_day": available[-1],
        "fill_day": available[-1] + 1,
        "shock_day": t,
        "actual_hedge_benefit_dollars": pnl,
        "points": points,
        "max_points": 2,
        "scope": (
            "all frozen catalysts"
            if catalysts is not None
            else "macro-only decision calendar"
        ),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    a = p.parse_args()
    schedule = a.root / "catalysts.json"
    receipt = verify(
        a.root, json.loads(schedule.read_text()) if schedule.is_file() else None
    )
    (a.root / "macro-component-witness.json").write_text(json.dumps(receipt, indent=2))
    print(
        receipt["decision_day"],
        receipt["fill_day"],
        receipt["shock_day"],
        round(receipt["actual_hedge_benefit_dollars"], 2),
    )
