"""Initial manufacturing releases. Values and periods are pinned to the issuer's dated releases."""

from datetime import datetime
from pathlib import Path
import calendar
import re
from .sources import ET

# The calendar is published by ISM; January 5 incorporates its own holiday.
RELEASES = (
    "2025-12-01",
    "2026-01-05",
    "2026-02-02",
    "2026-03-02",
    "2026-04-01",
    "2026-05-01",
    "2026-06-01",
    "2026-07-01",
    "2026-08-03",
    "2026-09-01",
    "2026-10-01",
    "2026-11-02",
)


def records():
    path = Path(__file__).parent / "source_manifests/ism-releases.txt"
    urls = path.read_text().splitlines()
    results = {}
    for url in urls:
        m = re.search(
            r"/manufacturing-pmi-at-(\d+(?:-\d)?)-([a-z]+)-(20\d\d)-ism-manufacturing-pmi-report-\d+\.html$",
            url,
        )
        if not m:
            raise ValueError("Unrecognized original publisher release")
        month = list(calendar.month_name).index(m[2].capitalize())
        key = f"{m[3]}-{month:02}"
        if key in results:
            raise ValueError("Duplicated survey month")
        results[key] = float(m[1].replace("-", ".")), url
    if len(results) != 12:
        raise ValueError("Missing manufacturing surveys")
    for (period, (level, url)), release in zip(sorted(results.items()), RELEASES):
        d = datetime.fromisoformat(release + "T10:00:00").replace(tzinfo=ET)
        ref = datetime.strptime(period, "%Y-%m")
        month_id = d.year * 12 + d.month - 1
        if month_id != ref.year * 12 + ref.month:
            raise ValueError("Survey released in the wrong month")
        yield (
            "macro_sector_briefs",
            "",
            int(d.timestamp()),
            "ism-manufacturing/" + period,
            "US manufacturing PMI release",
            f"Survey period ends {calendar.month_name[ref.month]} {ref.year}. ISM manufacturing purchasing managers index: {level:.1f}. "
            "An index above 50 indicates expanding manufacturing activity; below 50 indicates contraction.",
            url,
        )
