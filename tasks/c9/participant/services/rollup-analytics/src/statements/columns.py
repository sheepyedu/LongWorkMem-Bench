"""Vocabulary of the clearing statement register as seen by the reporting desk."""
from dataclasses import dataclass
from datetime import date,timedelta


from .statement_fields import Column, COLUMNS, resolve


def read_entry(entry):
    at=entry["effective_at"]
    day=at//86400
    try:
        month=(date(1970,1,1)+timedelta(days=day)).isoformat()[:7]
    except (ValueError,OverflowError) as exc:
        raise ValueError("statement epoch is outside the calendar range") from exc
    gross=entry["gross_atoms"]
    fee=entry["fee_atoms"]
    posted=entry.get("posted_at")
    values={"posting":entry["position"],"file_reference":entry["journal_ref"],
            "booking":entry.get("booking_ref"),"account":entry["cohort"],"market":entry["region"],
            "basis":entry.get("authority"),"kind":entry.get("kind"),"commitment":at,
            "day":day,"publication":posted,"lag":None if posted is None else posted-at,"period":month,
            "gross":gross,"fees":fee,"net":gross-fee,
            "direction":"debit" if gross>0 else "credit" if gross<0 else "zero"}
    for k,v in values.items():
        COLUMNS[k].check(v)
    return values
