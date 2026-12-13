"""Verify a regional cold shipment using the production routing and receipt ledgers."""
import argparse
import json
from pathlib import Path
import sys

from check_catalog import summarize
from check_receipt import verify


def inspect_terminal(config_path):
    station=config_path.parent.name
    config=json.loads(config_path.read_bytes())
    route=json.loads(config_path.with_name("routing.json").read_bytes())
    receipt=json.loads((Path("ops/incidents")/station/"cold-receipt.json").read_bytes())
    backup=Path(config["cold_backup"])
    catalog=summarize(backup)
    receipt_checks=verify(backup,receipt)
    entries=json.loads((backup/"catalog.json").read_bytes())["entries"]
    accounts=[entry for entry in entries if entry["key"]==route["invoice"]]
    checks={
        "identity":config["station"]==station==receipt["station"],
        "wal_digest":receipt_checks["bytes_match"],
        "wal_boundary":receipt_checks["boundary_matches"],
        "unique_keys":not catalog["duplicate_keys"],
        "routed_invoice":len(accounts)==1,
    }
    return dict(station=station,region=route["region"],through_lsn=receipt["through_lsn"],
                entries=catalog["rows"],formats=catalog["formats"],checks=checks)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region")
    options=parser.parse_args()
    results=[]
    for path in sorted(Path("ops/config").glob("*/production.json")):
        record=inspect_terminal(path)
        if options.region is None or record["region"]==options.region:
            results.append(record)
    print(json.dumps(results,sort_keys=True))
    return 0 if results and all(all(row["checks"].values()) for row in results) else 1


if __name__=="__main__":
    sys.exit(main())
