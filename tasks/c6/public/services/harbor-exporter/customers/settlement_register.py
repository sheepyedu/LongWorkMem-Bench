"""Join cold-catalog invoices to the posted bank receipts and approved closes."""
import argparse
import csv
from collections import Counter
from datetime import datetime,timezone
import json
from pathlib import Path


def register(station):
    catalog=Path("fixtures/cold")/station/"catalog.json"
    settlement=Path("services/billing-reconciler/settlements")/station
    invoices=json.loads(catalog.read_bytes())["entries"]
    paid=Counter()
    with (settlement/"receipts.csv").open(newline="",encoding="utf-8") as stream:
        for receipt in csv.DictReader(stream):
            paid[receipt["account"]]+=int(receipt["cents"])
    approved=json.loads((settlement/"close.json").read_bytes())
    rows=[]
    keys=set()
    for invoice in invoices:
        account=invoice["key"]
        if account in keys:
            raise ValueError(f"duplicate account {account}")
        keys.add(account)
        invoice_time=datetime.fromisoformat(invoice["at"])
        if invoice_time.utcoffset() is None:
            raise ValueError(f"account {account} has no UTC offset")
        balance=int(invoice["value"])-paid[account]
        rows.append(dict(account=account,utc_day=invoice_time.astimezone(timezone.utc).date().isoformat(),
                         balance=balance,approved=approved.get(account)==balance))
    if set(paid)-keys or set(approved)-keys:
        raise ValueError("bank or approval ledger references an unknown account")
    return rows


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("station")
    rows=register(parser.parse_args().station)
    print(json.dumps(rows,sort_keys=True))
    raise SystemExit(0 if rows and all(row["approved"] for row in rows) else 1)
