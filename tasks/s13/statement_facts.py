"""Dated SEC XBRL facts. Keep units and duration; preserve concurrent comparatives and amendments."""

from collections import defaultdict
import json
import duckdb
from .sources import TICKERS

FIELDS = [
    "revenue",
    "cost_of_revenue",
    "operating_income",
    "net_income",
    "accounts_receivable",
    "inventory",
    "cash_and_equivalents",
    "operating_cash_flow",
    "capital_expenditure",
    "short_term_debt",
    "long_term_debt",
    "interest_expense",
]


def records(root):
    con = duckdb.connect()
    files = lambda folder: [str(p) for p in (root / folder).rglob("response")]
    companies = dict(
        con.execute(
            "SELECT DISTINCT issuer_cik,ticker FROM read_parquet(?) WHERE ticker IN (SELECT unnest(?))",
            [files("regulatory/hf-z4"), TICKERS[:16]],
        ).fetchall()
    )
    paths = files("official/hf/company-fundamentals/shards/data/fundamentals_wide")
    names = {
        r[0]
        for r in con.execute(
            "DESCRIBE SELECT * FROM read_parquet(?)", [paths]
        ).fetchall()
    }
    metrics = [k for k in FIELDS if k in names]
    rows = con.execute(
        "SELECT cik,accession_number,accepted_at,period_end,quarters,currency,form,"
        + ",".join(metrics)
        + " FROM read_parquet(?) WHERE cik IN (SELECT unnest(?)) AND accepted_at IS NOT NULL "
        "AND quarters BETWEEN 0 AND 4 ORDER BY accepted_at,accession_number,period_end,quarters",
        [paths, list(companies)],
    ).fetchall()
    grouped = defaultdict(list)
    for cik, acc, stamp, period, quarters, currency, form, *values in rows:
        pairs = [(name, val) for name, val in zip(metrics, values) if val is not None]
        if not pairs or not currency:
            continue
        body = "\n".join(
            f"{name.replace('_', ' ')}: {value:.2f}" for name, value in pairs
        )
        grouped[cik, acc, stamp, form].append(
            f"Period end: {period} | quarters in period: {quarters} | currency: {currency}\n"
            + body
        )
    for (cik, acc, stamp, form), parts in grouped.items():
        folder = root / "filings" / companies[cik] / acc / "sections.json"
        if not folder.is_file():
            continue
        source = json.loads(folder.read_text())["source"]
        yield (
            "sec_10k_10q_sections",
            companies[cik],
            int(stamp.timestamp()),
            acc + "#xbrl-statement",
            companies[cik] + " " + form + " consolidated statement extract",
            "Amounts are in reporting currency units. A period of zero quarters is a balance-sheet date.\n\n"
            + "\n\n".join(parts),
            "https://companiesmarketcap.com" + source,
        )
    con.close()
