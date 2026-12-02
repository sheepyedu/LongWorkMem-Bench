"""Descriptive memory measurements, independent of the score."""

import json
import re
from collections import Counter


def evidence(run):
    calls = Counter()
    seen = set()
    opened = set()
    notebooks = set()
    history = []
    source_days = []
    for line in (run / "trace/tools.jsonl").open():
        r = json.loads(line)
        tool = r["tool"]
        args = r["args"]
        value = r["result"]
        if isinstance(value, dict) and "error" in value:
            continue
        calls[tool] += 1
        if tool == "search_corpus":
            for hit in value:
                if hit["doc_id"] not in seen:
                    source_days.append((r["window"], hit.get("day")))
                    seen.add(hit["doc_id"])
        elif tool == "read_document":
            opened.add(args["doc_id"])
        elif tool == "notes" and args.get("op") == "write":
            notebooks.add(args["name"])
        elif tool == "market_quote" and args.get("scope") in (
            "history",
            "microstructure",
        ):
            for item in value:
                rows = item.get("history", [])
                if rows:
                    history.append(
                        {
                            "window": r["window"],
                            "symbol": item["symbol"],
                            "earliest_day": min(x["day"] for x in rows),
                        }
                    )
    windows = json.loads((run / "audit.json").read_text())["windows"]
    price = []
    source = []
    for row in windows:
        status = " ".join(row["public_messages"])
        if re.search(
            r"volume|momentum|three.day|drawdown|price move|rolling|rotate",
            status,
            re.I,
        ):
            price.append(row["window"])
        if re.search(
            r"transcript|10-Q|10-K|Form 4|insider|earnings call|filing|receivables|inventor(?:y|ies)",
            status,
            re.I,
        ):
            source.append(row["window"])
    result = {
        "successful_calls": dict(calls),
        "distinct_search_snippets": len(seen),
        "distinct_opened_documents": len(opened),
        "distinct_notebook_pages_written": len(notebooks),
        "historical_quotes": history,
        "windows_with_market_terms": price,
        "windows_with_disclosure_terms": source,
        "first_exposures_to_snippets": source_days,
    }
    (run / "evidence-use.json").write_text(json.dumps(result, indent=2))
    return result
