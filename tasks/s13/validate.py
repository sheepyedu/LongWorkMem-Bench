"""Audit the *actual* release vault. Return measured deficits even on a partial build."""

import argparse, hashlib, json
from pathlib import Path
import sqlite3
from .vault import COUNTS


def audit(path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        issues = []
        checks = {}

        def test(key, v, detail):
            checks[key] = bool(v)
            if not v:
                issues.append(detail)

        counts = dict(
            db.execute("SELECT category,count(*) FROM docs GROUP BY category")
        )
        for k, n in COUNTS.items():
            test(
                k,
                counts.get(k, 0) == n,
                {"category": k, "expected": n, "actual": counts.get(k, 0)},
            )
        symbols = list(db.execute("SELECT symbol,sector,hedge FROM instruments"))
        test(
            "universe",
            len(symbols) == 20 and sum(s[2] for s in symbols) == 4,
            "Need 16 equities and four ETFs",
        )
        days = [r[0] for r in db.execute("SELECT day FROM sessions ORDER BY day")]
        test(
            "sessions",
            days == list(range(-125, 253)),
            "Expected 126 warmup and 252 execution sessions",
        )
        pubs, invalid = db.execute(
            "SELECT count(*),sum(m.loan_observed_utc>s.cutoff_utc OR m.short_published_utc>s.cutoff_utc "
            "OR m.shares_disclosed>m.short_settlement OR m.short_published_utc IS NULL) "
            "FROM micro_publication m JOIN sessions s USING(day)"
        ).fetchone()
        test(
            "publication_times",
            pubs == 20 * 378 and invalid == 0,
            {"micro_rows": pubs, "invalid_publication_order": invalid},
        )
        prices, si, fees = db.execute(
            "SELECT count(*),sum(si_pct is null),sum(borrow_pct is null and borrow_qty>0) FROM bars"
        ).fetchone()
        test("bars", prices == 20 * 378, "Incomplete bar matrix")
        test("short_interest", si == 0, {"missing_short_interest": si})
        test("borrow", fees == 0, {"missing_borrow_rates_on_lendable": fees})
        bad = db.execute(
            "SELECT count(*) FROM docs WHERE trim(body)='' OR trim(title)='' OR trim(source_ref)=''"
        ).fetchone()[0]
        test("content", not bad, {"empty_docs": bad})
        repeat = db.execute(
            "SELECT count(*) FROM (SELECT sha FROM docs GROUP BY sha HAVING count(*)>1)"
        ).fetchone()[0]
        test("distinct_text", not repeat, {"duplicates": repeat})
        corrupt = sum(
            hashlib.sha256(body.encode()).hexdigest() != sha
            for body, sha in db.execute("SELECT body,sha FROM docs")
        )
        test("hash", not corrupt, {"corrupt_bodies": corrupt})
        test(
            "sqlite",
            db.execute("PRAGMA integrity_check").fetchone()[0] == "ok",
            "SQLite failed integrity_check",
        )
        return {
            "counts": counts,
            "checks": checks,
            "issues": issues,
            "structural_pass": all(checks.values()),
        }
    finally:
        db.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("vault", type=Path)
    report = audit(p.parse_args().vault)
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["structural_pass"] else 1)
