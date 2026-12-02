"""Emit one source document per release, auction event, or full daily Treasury curve."""

from collections import defaultdict
import json

import pyarrow.parquet as pq


def rows(root, dataset, table, columns=None):
    files = sorted(
        (root / "official/hf" / dataset / "shards/data" / table).rglob("response")
    )
    if not files:
        raise ValueError(f"Missing source table {dataset}/{table}")
    for file in files:
        for batch in pq.ParquetFile(file).iter_batches(columns=columns):
            yield from batch.to_pylist()


def data_lines(row, fields):
    return "\n".join(
        k.replace("_", " ") + ": " + str(row[k])
        for k in fields
        if row.get(k) is not None
    )


def records(root):
    from .monthly_surveys import records as survey_records

    yield from survey_records()
    category = "macro_sector_briefs"
    from datetime import datetime
    from .sources import ET

    stamp = int(datetime(2026, 11, 10, 8, 30, tzinfo=ET).timestamp())
    yield (
        category,
        "",
        stamp,
        "BLS-USDL-26-1685",
        "BLS CPI release",
        "US consumer prices, October 2026. Seasonally adjusted monthly changes, percent. All items 0.4; "
        "prior month 0.6. Excluding food and energy 0.3. Shelter 0.3. Food 0.5. Energy 0.7. "
        "Medical care 0.3. Hospital services 0.8. Unadjusted CPI-U level 337.511, base 1982–84 = 100.",
        "https://www.bls.gov/news.release/archives/cpi_11102026.htm",
    )
    for file in sorted((root / "macro/articles").glob("*/article.json")):
        doc = json.loads(file.read_text())
        yield (
            category,
            "",
            doc["available_utc"],
            doc["url"],
            doc["title"],
            doc["body"],
            doc["url"],
        )
    for r in rows(root, "fomc-events", "documents"):
        if r["knowledge_date"] and r["text"] and len(r["text"]) >= 200:
            yield (
                category,
                "",
                int(r["knowledge_date"].timestamp()),
                r["document_id"],
                r["title"],
                r["text"],
                r["source_url"],
            )
    releases = defaultdict(list)
    for r in rows(root, "us-economic-events", "events"):
        if r["actual"] is not None and r["release_id"] and r["knowledge_date"]:
            releases[(r["release_id"], r["knowledge_date"])].append(r)
    for (ident, stamp), parts in sorted(releases.items()):
        part = parts[0]
        lines = []
        for r in sorted(parts, key=lambda r: r["indicator"]):
            lines.append(
                r["title"]
                + "\n"
                + data_lines(
                    r,
                    [
                        "reference_period",
                        "actual",
                        "unit",
                        "frequency",
                        "previous",
                        "revised_previous",
                        "previous_revision",
                        "seasonal_adjustment",
                        "measure",
                        "estimate_stage",
                        "value_method",
                    ],
                )
            )
        yield (
            category,
            "",
            int(stamp.timestamp()),
            ident,
            part["agency"] + " " + part["release_family"] + " release",
            "\n\n".join(lines),
            part["source_url"],
        )
    for name, fields in [
        (
            "auction_announcements",
            [
                "offering_amount",
                "security_type",
                "security_term",
                "announcement_date",
                "auction_date",
                "issue_date",
                "maturity_date",
                "competitive_close_at",
                "noncompetitive_close_at",
                "reopening",
                "maturing_amount",
            ],
        ),
        (
            "auction_results",
            [
                "security_type",
                "security_term",
                "auction_date",
                "auction_format",
                "offering_amount",
                "total_tendered",
                "total_accepted",
                "competitive_tendered",
                "competitive_accepted",
                "noncompetitive_accepted",
                "high_yield",
                "median_yield",
                "price_per_100",
                "bid_to_cover",
                "allocation_percentage",
                "direct_bidder_accepted",
                "primary_dealer_accepted",
                "indirect_bidder_accepted",
            ],
        ),
    ]:
        for r in rows(root, "us-treasury-events", name):
            if not r["knowledge_date"] or not r["source_url"]:
                continue
            body = data_lines(r, fields)
            yield (
                category,
                "",
                int(r["knowledge_date"].timestamp()),
                name + "/" + str(r["auction_id"]),
                f"US Treasury {r['security_term']} {r['security_type']} {name.replace('_', ' ')}",
                body,
                r["source_url"],
            )
    from .treasury import records as treasury_records

    yield from treasury_records(root)
