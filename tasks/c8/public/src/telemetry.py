"""Read archived station slices and desk experiment receipts into keyed measurements."""

import csv
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
from pathlib import Path


def number(value):
    if value is None or value in ("", "NA", "offline", "null"):
        return None
    try:
        measured = float(value)
    except (TypeError,ValueError):
        return None
    return measured if math.isfinite(measured) else None


def timestamp(value):
    if isinstance(value,(float,int)) and not isinstance(value,bool):
        return float(value)
    text = str(value).strip()
    try:
        return float(text)
    except ValueError:
        parsed = datetime.fromisoformat(text.replace("Z","+00:00"))
        if parsed.tzinfo is None:
            raise ValueError("civil station time needs a UTC offset")
        return parsed.astimezone(timezone.utc).timestamp()


@dataclass
class Slice:
    channels: tuple
    rows: list
    issues: list

    def column(self, name):
        if name not in self.channels:
            raise KeyError(name)
        return [row.get(name) for row in self.rows]

    def interval(self, first, last):
        return Slice(self.channels,[r for r in self.rows if first<=r["tick"]<last],list(self.issues))

    def aligned(self, requested):
        """Use None for an absent transmitter. It must never turn into a physical zero."""
        return [[row.get(key) for key in requested] for row in self.rows]


def read_slice(path):
    path = Path(path)
    if path.suffix==".csv":
        with path.open(encoding="utf-8-sig",newline="") as f:
            rows = list(csv.DictReader(f))
    elif path.suffix==".jsonl":
        rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    else:
        payload = json.loads(path.read_text())
        table = payload.get("measurements",payload)
        if table==[]:
            return Slice((),[],["experiment ended before a sample was acquired"])
        names = table["channels"]
        if len(set(names))!=len(names):
            raise ValueError("repeated point names")
        rows = [dict(zip(names,line,strict=True)) for line in table["rows"]]
    normalized, issues, names = [], [], {}
    for index,row in enumerate(rows):
        if not isinstance(row,dict):
            raise ValueError("expected one object per measurement")
        raw = row.get("tick",row.get("timestamp"))
        if raw is None:
            issues.append((index,"missing station time"))
            continue
        instant = timestamp(raw)
        item = {"tick":instant}
        for name,value in row.items():
            if name in ("timestamp","tick","zone","quality"):
                continue
            names[name] = True
            item[name] = number(value)
        if normalized and instant<=normalized[-1]["tick"]:
            issues.append((index,"out of sequence or duplicate station time"))
        normalized.append(item)
    return Slice(tuple(names),normalized,issues)


def clean_index(rows, prefer="last"):
    """Chronological view for analysis. The raw returned slice retains wire order."""
    if prefer not in ("first","last"):
        raise ValueError("choose first or last for duplicate station time")
    ordered = {}
    for row in rows:
        tick = row["tick"]
        if prefer=="last" or tick not in ordered:
            ordered[tick] = row
    return [ordered[tick] for tick in sorted(ordered)]


def align_clock(left,right,tolerance):
    """Nearest acquired pair within the commissioning clock allowance.

    Each sample on the secondary recorder may be paired only once. Equal-distance
    ties select the earlier sample so another engineer can reproduce the join.
    Missing primary rows are retained alongside None for reconciliation.
    """
    from bisect import bisect_left
    if tolerance<0:
        raise ValueError("negative clock allowance")
    secondary=clean_index(right)
    times=[r["tick"] for r in secondary]
    start=0
    for sample in clean_index(left):
        position=bisect_left(times,sample["tick"],lo=start)
        options=[i for i in (position-1,position) if start<=i<len(times)]
        if not options:
            yield sample,None
            continue
        best=min(options,key=lambda i:(abs(times[i]-sample["tick"]),times[i]))
        if abs(times[best]-sample["tick"])>tolerance:
            yield sample,None
        else:
            start=best+1
            yield sample,secondary[best]


def runs_of_missing(rows,name):
    result=[]
    first=None
    previous=None
    for row in rows:
        if row.get(name) is None:
            if first is None:
                first=row["tick"]
            previous=row["tick"]
        elif first is not None:
            result.append((first,previous))
            first=None
    if first is not None:
        result.append((first,previous))
    return result
