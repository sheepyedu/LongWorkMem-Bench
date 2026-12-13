"""Normalize immutable observations from downloaded public-source snapshots."""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import zipfile

from .contracts import wire

DATA = Path(__file__).parent / "data"


def sha256(blob):
    return hashlib.sha256(blob).hexdigest()


def prepare(raw):
    from openpyxl import load_workbook

    urls = json.loads((raw / "urls.json").read_bytes())
    soi = []
    table = load_workbook(raw / "irs-soi.xlsx", read_only=True, data_only=True).active
    for row in table.values:
        selected = [row[i] for i in (1, 3, 5, 6, 7, 8, 9, 10)]
        if not isinstance(row[0], str) or not all(isinstance(x, (int, float)) for x in selected):
            continue
        soi.append([row[0].strip(), *selected])
    with zipfile.ZipFile(raw / "fx.zip") as file:
        reader = csv.DictReader(io.TextIOWrapper(file.open(file.namelist()[0]), encoding="utf-8-sig"))
        fx = [[row[k] for k in ("Date", "USD", "GBP", "SGD", "CAD", "CHF", "JPY")]
              for row in reader if "2022-01-01" <= row["Date"] <= "2026-03-31"]
    fx.sort(key=lambda row: row[0])
    sec = []
    names = ("RevenueFromContractWithCustomerExcludingAssessedTax", "ResearchAndDevelopmentExpense",
             "IncomeTaxExpenseBenefit", "IncomeTaxesPaidNet", "OperatingIncomeLoss",
             "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
             "EffectiveIncomeTaxRateContinuingOperations", "UnrecognizedTaxBenefits",
             "UnrecognizedTaxBenefitsIncreasesResultingFromCurrentPeriodTaxPositions",
             "UnrecognizedTaxBenefitsIncreasesResultingFromPriorPeriodTaxPositions",
             "UnrecognizedTaxBenefitsDecreasesResultingFromPriorPeriodTaxPositions",
             "UnrecognizedTaxBenefitsDecreasesResultingFromSettlementsWithTaxingAuthorities",
             "UnrecognizedTaxBenefitsReductionsResultingFromLapseOfApplicableStatuteOfLimitations",
             "IncomeTaxReconciliationTaxCreditsResearch", "IncomeTaxReconciliationTaxCreditsForeign",
             "IncomeTaxReconciliationStateAndLocalIncomeTaxes", "PropertyPlantAndEquipmentNet",
             "Assets", "PaymentsToAcquirePropertyPlantAndEquipment", "GrossProfit")
    for path in sorted(raw.glob("edgar*.json")):
        data = json.loads(path.read_bytes())
        for name in names:
            values = data.get("facts", {}).get("us-gaap", {}).get(name, {}).get("units", {})
            unique = {}
            for unit, records in sorted(values.items()):
                for fact in records:
                    if (fact.get("form") != "10-K" or not "2022-01-01" <= fact["end"] <= "2025-12-31"
                            or fact["filed"] > "2026-03-31"):
                        continue
                    if fact.get("start") and (int(fact["end"][:4]) - int(fact["start"][:4]) > 1):
                        continue
                    key = (unit, fact.get("start", ""), fact["end"])
                    # Keep the latest available audited observation for a dated unit/period.
                    unique[key] = [data["entityName"], name, unit, key[1], key[2],
                                   fact["val"], fact["accn"], fact["filed"]]
            sec.extend(unique[key] for key in sorted(unique))
    derived = {"fx": fx, "soi": soi, "sec": sec}
    if min(map(len, derived.values())) < 50:
        raise ValueError("A public source produced insufficient observations")
    manifest = {name: {"url": url, "sha256": sha256((raw / name).read_bytes()),
                       "bytes": (raw / name).stat().st_size}
                for name, url in sorted(urls.items()) if (raw / name).is_file()}
    return derived, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("--out", type=Path, default=DATA)
    parser.add_argument("--verify-inputs", action="store_true")
    args = parser.parse_args()
    derived, manifest = prepare(args.raw)
    package = wire(derived) + b"\n"
    provenance = {
        "as_of": "2026-12-05",
        "normalized_sha256": sha256(package),
        "observations": {key: len(rows) for key, rows in derived.items()},
        "snapshots": manifest,
        "rule_links": {
            "ca_court": "https://www.ftb.ca.gov/about-ftb/meetings/taxpayer-bill-of-rights/2025-CalTax-FTB-TBOR-Reply.pdf",
            "wa_wholesale": "https://dor.wa.gov/forms-publications/publications-subject/special-notices/bo-tax-rate-increases-05-certain-activities-and-new-line-codes",
            "irs_edgar_disclosures": "https://www.sec.gov/Archives/edgar/data/789019/000095017025100235/msft-20250630.htm",
            "sec6501": "https://www.irs.gov/irm/part5/irm_05-017-004",
        },
    }
    if args.verify_inputs:
        pinned = json.loads((args.out / "provenance_manifest.json").read_bytes())
        if provenance != pinned or package != (args.out / "observations.json").read_bytes():
            raise SystemExit("The extracted public observations or source snapshot hashes differ")
    else:
        (args.out / "observations.json").write_bytes(package)
        (args.out / "provenance_manifest.json").write_text(json.dumps(provenance, indent=2) + "\n")


if __name__ == "__main__":
    main()
