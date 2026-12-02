"""Intake of conflicting dispatch notices and independently signed field receipts."""

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path


def utc(value):
    result = datetime.fromisoformat(value.replace("Z","+00:00"))
    if result.tzinfo is None:
        raise ValueError(f"missing time zone in {value}")
    return result.astimezone(timezone.utc)


@dataclass(frozen=True)
class Notice:
    ticket: str
    issuer: str
    site: str
    issued: datetime
    effective: datetime
    kind: str
    source: str


def load_notices(folder):
    notices,receipts = [],[]
    for file in sorted(Path(folder).rglob("*.json")):
        data=json.loads(file.read_text())
        if data.get("type")=="notice-book":
            for item in data["records"]:
                notices.append(Notice(item["ticket"],item["issuer"],item["site"],
                    utc(item["issued"]),utc(item["effective"]),item["kind"],str(file)))
        elif data.get("type")=="receipt-book":
            receipts.extend(dict(row,source=str(file)) for row in data["records"])
    return notices,receipts


def receipt_index(receipts):
    """Keep all receipts for an order, including return-to-sender and superseded copies."""
    index={}
    for receipt in receipts:
        index.setdefault((receipt.get("ticket"),receipt.get("site")),[]).append(receipt)
    for values in index.values():
        values.sort(key=lambda r:utc(r["signed_at"]))
    return index


def applicable(notices, receipts, site, cutoff):
    """Return the dated issue chain with delivery evidence attached for local review."""
    cutoff=utc(cutoff) if isinstance(cutoff,str) else cutoff
    address=receipt_index(receipts)
    result=[]
    for notice in sorted(notices,key=lambda n:(n.effective,n.issued,n.ticket)):
        if notice.site!=site or max(notice.issued,notice.effective)>cutoff:
            continue
        matches=[r for r in address.get((notice.ticket,site),[]) if utc(r["signed_at"])<=cutoff]
        result.append((notice,matches))
    return result


def case_timeline(notices,receipts,site):
    """Keep issue, effective time and physical receipt as independent events."""
    events=[]
    keys=set()
    for notice in notices:
        if notice.site!=site:
            continue
        keys.add(notice.ticket)
        events.append((notice.issued,"issued",notice.ticket,notice.source))
        events.append((notice.effective,"effective",notice.ticket,notice.source))
    for row in receipts:
        if row.get("site")==site and row.get("ticket") in keys:
            events.append((utc(row["signed_at"]),row.get("result","unknown"),row["ticket"],row.get("source")))
    return sorted(events,key=lambda e:(e[0],e[2],e[1]))


def missing_receivers(notices,receipts,cutoff):
    """Queue open deliveries for a clerk. A rejected delivery is still recorded."""
    instant=utc(cutoff) if isinstance(cutoff,str) else cutoff
    index=receipt_index(receipts)
    result=[]
    for notice in notices:
        if notice.issued>instant:
            continue
        delivered=[row for row in index.get((notice.ticket,notice.site),[])
                   if utc(row["signed_at"])<=instant]
        if not delivered or not any(row.get("receiver") for row in delivered):
            result.append({"ticket":notice.ticket,"site":notice.site,
                           "issued":notice.issued.isoformat(),"source":notice.source})
    return result
