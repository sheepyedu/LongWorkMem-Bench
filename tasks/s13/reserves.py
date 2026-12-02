"""Choose mandatory source sections before allocating the rest of the public corpus."""

from collections import defaultdict
import json
from pathlib import Path
import re
from .sources import TICKERS

TOPICS = {
    "management": r"management.{0,9}discussion|results of operations",
    "debt": r"interest rate risk|credit agreement|floating.rate",
    "receivables": r"accounts receivable|trade receivables",
    "cash_flow": r"net cash (?:used in|provided by)|cash flows from operating activities",
    "inventory": r"inventories|inventory reserves?",
    "supply_chain": r"major customers?|customer concentration|order backlog|remaining performance obligations",
}


def reserves(root):
    registry = json.load((root / "event-registry.json").open())
    data = list(map(json.loads, (root / "candidate-disclosures.jsonl").open()))
    available = {r["source_id"] for r in data}
    needed = {e["evidence_id"] for e in registry if e["kind"] == "macro"}
    reversal = {
        acc for e in registry if e["kind"] == "reversal" for acc in e["sources"]
    }
    periods = defaultdict(set)
    for e in registry:
        if e["kind"] == "earnings":
            periods[e["issuer"]].add(e["period"])
    req = defaultdict(set)
    req["sec_10k_10q_sections"].update(needed)
    req["macro_sector_briefs"].update(
        key
        for key in available
        if key.startswith("h15-curve/") and key.split("/")[1] >= "2025-11-25"
    )
    req["macro_sector_briefs"].update(
        key for key in available if key.startswith("ism-manufacturing/")
    )
    for r in data:
        if r["category"] == "macro_sector_briefs" and (
            "CPI release" in r["title"]
            or r["source_id"] == "BLS-USDL-26-1685"
            or ("FOMC" in r["title"] and "statement" in r["title"].lower())
        ):
            req["macro_sector_briefs"].add(r["source_id"])
    openings = []
    for s in TICKERS[:16]:
        filings = [
            json.load(f.open()) for f in (root / "filings" / s).glob("*/sections.json")
        ]
        prior = sorted(
            (x for x in filings if x["filed"] and x["filed"] <= "2025-11-26"),
            key=lambda x: x["asof"],
            reverse=True,
        )
        early = [next(x for x in prior if x["form"] == "10-K")] + [
            x for x in prior if x["form"] == "10-Q"
        ][:2]
        if len(early) != 3:
            raise ValueError("Missing opening 10-K or two 10-Qs for " + s)
        later = [
            x
            for x in filings
            if x["filed"] and "2025-11-27" <= x["filed"] <= "2026-11-30"
        ]
        selected = {
            x["accession"]: x
            for x in early + later + [x for x in filings if x["accession"] in reversal]
        }
        for acc, x in selected.items():
            if acc + "#xbrl-statement" in available:
                req["sec_10k_10q_sections"].add(acc + "#xbrl-statement")
            for _, pattern in TOPICS.items():
                first = next(
                    (
                        i
                        for i, body in enumerate(x["sections"])
                        if f"{acc}#{i}" in available
                        and len(body) >= 600
                        and re.search(pattern, body, re.I)
                    ),
                    None,
                )
                if first is not None:
                    req["sec_10k_10q_sections"].add(f"{acc}#{first}")
        transcripts = []
        for file in (root / "transcripts" / s).glob("*/parsed.json"):
            x = json.load(file.open())
            transcripts.append((x["published_day"], file.parent.name, x))
        priors = sorted(
            (rec for rec in transcripts if rec[0] <= "2025-11-26"), reverse=True
        )[:2]
        if len(priors) != 2:
            raise ValueError("Missing prior calls for " + s)
        for _, k, x in priors + [rec for rec in transcripts if rec[1] in periods[s]]:
            # Opening prepared remarks and later Q&A provide distinct evidence.
            from .call_sections import segments

            eligible = [
                i
                for i, body in segments(x["turns"])
                if f"{s}/{k}#{i}" in available and len(body) >= 220
            ]
            if len(eligible) < 3:
                raise ValueError("Incomplete call " + k)
            for i in (eligible[0], eligible[len(eligible) // 2], eligible[-1]):
                req["earnings_transcripts"].add(f"{s}/{k}#{i}")
        openings.append(
            {
                "issuer": s,
                "filings": [x["accession"] for x in early],
                "call_periods": [k for _, k, _ in priors],
            }
        )
    result = {k: sorted(v) for k, v in req.items()}
    (root / "reserves.json").write_text(json.dumps(result, indent=2))
    (root / "opening-evidence.json").write_text(json.dumps(openings, indent=2))
    return result


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    a = p.parse_args()
    print({k: len(v) for k, v in reserves(a.root).items()})
