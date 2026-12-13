"""Interpret statement cash and directions without binary floating point."""
from datetime import datetime
import re
from bankbook.calendar import day


from .denomination import cash, minor_text, direction


def booking_date(reader,node,path):
    dates=reader.all(node,path+"/Dt")
    times=reader.all(node,path+"/DtTm")
    if len(dates)+len(times)!=1:
        raise ValueError("statement date choice is absent or ambiguous at "+path)
    if dates:
        return day(dates[0].text).isoformat()
    value=times[0].text
    if not isinstance(value,str) or "T" not in value:
        raise ValueError("invalid local bank timestamp")
    try:
        parsed=datetime.fromisoformat(value.replace("Z","+00:00"))
    except ValueError as err:
        raise ValueError("invalid bank timestamp") from err
    # The value date belongs to the bank's printed local calendar, including an
    # explicitly offset midnight. Converting it to UTC here moves some transfers a day.
    return parsed.date().isoformat()


def endpoints(reader,statement,currency):
    facts={}
    for balance in reader.all(statement,"Bal"):
        key=reader.text(balance,"Tp/CdOrPrtry/Cd",optional=True)
        if key not in ("OPBD","CLBD"):
            continue
        if key in facts:raise ValueError("duplicate booked balance "+key)
        amount=cash(reader.one(balance,"Amt"),currency)
        sign=direction(reader.text(balance,"CdtDbtInd"))
        facts[key]=(booking_date(reader,balance,"Dt"),sign*amount)
    if set(facts)!={"OPBD","CLBD"}:
        raise ValueError("both opening and closing booked balances are required")
    return facts["OPBD"],facts["CLBD"]
