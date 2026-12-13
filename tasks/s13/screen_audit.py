"""Quantify what the frozen disclosure screens counted in the model's actual calls."""

import json
import re
from collections import Counter
from .vault import View

ACCESSION = re.compile(r"\d{10}-\d{2}-\d{6}")


def inspect(root, path):
    db = View.open(root / "market_vault.sqlite", 0).db
    results = []
    for r in (json.loads(x) for x in (path / "trace/tools.jsonl").open()):
        args = r["args"]
        if (
            r["tool"] != "screener"
            or args.get("signal") not in ("new_filings", "insider_cluster")
            or not r["result"]
            or not isinstance(r["result"], list)
        ):
            continue
        w = r["window"]
        panel = json.loads(
            (path / "trace" / f"prompt-{w}.txt").read_text().split("\n", 1)[1]
        )
        d = panel["session"]
        v = View(db, d)
        first = max(-125, d - args.get("window_days", 5))
        cats = (
            ("sec_form4",)
            if args["signal"] == "insider_cluster"
            else ("sec_form4", "sec_8k", "sec_10k_10q_sections")
        )
        for hit in r["result"]:
            s = hit["symbol"]
            docs = db.execute(
                "SELECT source_ref,body,category FROM docs JOIN tags USING(doc_id) WHERE symbol=? AND category IN ("
                + ",".join("?" for _ in cats)
                + ") AND published_utc>? AND published_utc<=?",
                (s, *cats, v.cutoff(first), v.cutoff(d)),
            ).fetchall()
            ids = {m[0] for ref, _, _ in docs if (m := ACCESSION.search(ref))}
            codes = Counter(
                m[1]
                for _, body, k in docs
                if k == "sec_form4"
                and (m := re.search(r"(?m)^transaction code: (\S+)", body))
            )
            results.append(
                {
                    "window": w,
                    "screen": args["signal"],
                    "ticker": s,
                    "returned_hits": hit["hits"],
                    "distinct_source_records": len({r[0] for r in docs}),
                    "distinct_filing_accessions": len(ids),
                    "transaction_codes": dict(codes),
                }
            )
    db.close()
    (path / "filing-screen-audit.json").write_text(json.dumps(results, indent=2))
    return results
