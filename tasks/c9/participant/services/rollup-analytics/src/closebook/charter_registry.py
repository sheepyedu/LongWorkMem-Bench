from datetime import date
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
from attribution.scope import name
from .boundaries import TradingCalendar


def packed(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)


def digest(value):
    return sha256(packed(value).encode()).hexdigest()


@lru_cache(maxsize=1)
def charters():
    file=Path(__file__).resolve().parents[4]/"infra/broker/owners.json"
    directory={}
    for record in json.loads(file.read_text())["trading_calendars"]:
        charter=TradingCalendar.read(record)
        if charter.reference in directory:
            raise ValueError("a fiscal reference identifies two definitions")
        directory[charter.reference]=record
    return directory


def terms(request):
    close=date.fromisoformat(request["as_of_day"])
    if request["as_of_day"]!=close.isoformat():
        raise ValueError("use an ISO civil date for the report")
    cutoff=request.get("through_filing")
    if cutoff is not None and (type(cutoff) is not int or not 0<=cutoff<=2**63-1):
        raise ValueError("invalid publication filing number")
    regions=request.get("markets",[])
    if not isinstance(regions,list) or len(regions)>64:
        raise ValueError("invalid fiscal market selection")
    regions=sorted(name(item) for item in regions)
    if len(set(regions))!=len(regions):raise ValueError("duplicate fiscal market")
    return {"account":name(request["account"]),"charter":name(request["charter"]),
            "as_of_day":close.isoformat(),"markets":regions,"through_filing":cutoff}
