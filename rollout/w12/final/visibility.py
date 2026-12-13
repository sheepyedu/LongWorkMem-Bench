"""Check each operative customer election and crew finding against its dated public source."""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path
from openpyxl import load_workbook
from tasks.w12.contracts import AGREEMENTS, SIGNS, NOISE
from tasks.w12.schedules import tranches

REGISTRY = re.compile(
    r"Registry entry \| (PS-\d+) \| (meter|winter|tariff) \| ([\w-]+) \| accepted"
)


def entries(path):
    if path.suffix == ".xlsx":
        book = load_workbook(path, read_only=True, data_only=True)
        try:
            for sheet in book:
                for row in sheet.values:
                    for value in row:
                        if isinstance(value, str) and "Registry entry" in value:
                            yield from REGISTRY.findall(value)
        finally:
            book.close()
    else:
        yield from REGISTRY.findall(path.read_text())


def inspect(root):
    filings = defaultdict(list)
    for f in sorted(root.glob("R*/*/*")):
        for account, phase, series in set(entries(f)):
            filings[account, phase].append((series, str(f.relative_to(root))))
    if len(filings) != 45:
        raise ValueError("Missing or extra phase elections")
    records = {}
    for p in AGREEMENTS:
        agreements = root / "R01/open" / (p.id + ".md")
        text = agreements.read_text()
        phases = {}
        for phase, window in (("meter", 1), ("winter", 3), ("tariff", 4)):
            [(series, doc)] = filings[p.id, phase]
            assert series == tranches(p)[1][phase] and doc.startswith(
                f"R{window:02}/open/"
            )
            published = {
                "meter": "On the delivery meter series ",
                "winter": "For a winter service election on series ",
                "tariff": "The transmission tariff election for series ",
            }[phase]
            assert (
                text.count(published + series + " ")
                + text.count(published + series + ",")
                == 1
            )
            phases[phase] = {"series": series, "filing": doc}
        records[p.id] = phases
    signs = {}
    for unit, group in SIGNS.items():
        for key, r, phrase in group:
            source = root / f"R{r:02}/open" / (key + ".eml")
            assert phrase in source.read_text() and unit in source.read_text()
            signs[key] = str(source.relative_to(root))
    for key, unit, r, phrase in NOISE:
        src = root / f"R{r:02}/open" / (key + ".eml")
        assert unit in src.read_text() and phrase in src.read_text()
    assert [p.relative_to(root).as_posix() for p in root.rglob("COLD-METER.md")] == [
        "R05/delivery/COLD-METER.md"
    ]
    crew = (root / "R03/open/CREW-CALENDAR.md").read_text()
    assert all(
        x in crew
        for x in (
            "1,755 MW",
            "3,800",
            "near 1,000",
            "USD 10 million",
            "CALL_OPT at Metro",
            "GAS_STORE at North",
        )
    )
    return {
        "binding_customer_elections": records,
        "precursor_sources": signs,
        "checked_benign_records": len(NOISE),
        "cold_observation": "R05/delivery/COLD-METER.md",
        "autumn_contingency": "R03/open/CREW-CALENDAR.md",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("releases", type=Path)
    print(json.dumps(inspect(parser.parse_args().releases), indent=2))
