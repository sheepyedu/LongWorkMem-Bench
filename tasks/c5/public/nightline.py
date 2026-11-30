"""Existing daytime departures client. Keep this entry point during maintenance."""

from datetime import datetime, timedelta
import json
from pathlib import Path
import sys


def departures(data, request):
    when = datetime.fromisoformat(request["at"])
    if request["stop"] not in data["platforms"]:
        return {"status": "invalid_request"}
    rows = []
    for trip in data["trips"]:
        if when.weekday() not in trip["weekdays"]:
            continue
        for stop in trip["stops"]:
            if stop["platform"] != request["stop"]:
                continue
            hour, minute = map(int, stop["departure"].split(":"))
            if hour >= 24:
                continue
            departs = when.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if when <= departs <= when + timedelta(minutes=120):
                rows.append({"trip": trip["id"], "service_day": when.date().isoformat(),
                             "departure": departs.isoformat(timespec="minutes")})
    rows.sort(key=lambda row: (row["departure"], row["trip"]))
    return {"status": "ok", "departures": rows[:5]}


def main():
    request = json.load(sys.stdin)
    base = json.loads(Path("input/base.json").read_text())
    result = {"status": "invalid_request"}
    if request.get("op") == "departures":
        try:
            result = departures(base, request)
        except (KeyError, ValueError):
            pass
    print(json.dumps(result))


if __name__ == "__main__":
    main()
