"""Offline author control, never included in the participant desk."""

import csv
from datetime import date, datetime, time, timedelta
from io import StringIO
import json
from pathlib import Path
import sys


def read(path):
    return json.loads(path.read_text())


def stamp(value):
    return value.isoformat(timespec="minutes")


class Timetable:
    def __init__(self, folder, revision):
        base = read(folder/"base.json")
        self.platforms = set(base["platforms"])
        self.trips = list(base["trips"])
        self.start = date.fromisoformat(base["start"])
        self.end = date.fromisoformat(base["end"])
        self.names = {}
        self.links = {}
        self.closures = []
        self.withdrawals = []
        self.corrections = {}
        for i in range(1,revision+1):
            bulletin = read(folder/"bulletins"/f"{i:02d}.json")
            self.platforms.update(bulletin.get("platforms",[]))
            self.trips.extend(bulletin.get("trips",[]))
            self.names.update(bulletin.get("rename",{}))
            self.links.update({(r["from"],r["to"]):r for r in bulletin.get("links",[])})
            self.closures.extend(bulletin.get("closures",[]))
            self.withdrawals.extend(bulletin.get("withdrawals",[]))
            self.corrections.update({(r["trip"],r["platform"],r["service_day"]):r
                                     for r in bulletin.get("corrections",[])})

    def name(self, original):
        return self.names.get(original,original)

    def validate_platform(self, identifier, legacy=False):
        current = {self.name(p):p for p in self.platforms}
        if legacy and identifier in self.platforms:
            return identifier
        return current[identifier]

    def journeys(self, when):
        # This fixture's service offsets are below 48 hours.
        for offset in (-1,0,1):
            day = when.date()+timedelta(days=offset)
            if not self.start <= day <= self.end:
                continue
            iso = day.isoformat()
            for trip in self.trips:
                if not trip["exceptions"].get(iso,day.weekday() in trip["weekdays"]):
                    continue
                stops = []
                for row in trip["stops"]:
                    change = self.corrections.get((trip["id"],row["platform"],iso), row)
                    times = []
                    for field in ("arrival","departure"):
                        hour, minute = map(int,change[field].split(":"))
                        times.append(datetime.combine(day,time())+timedelta(hours=hour,minutes=minute))
                    stops.append((row["platform"],*times))
                yield trip,iso,stops

    def departures(self, request, when):
        platform = self.validate_platform(request["stop"], request["op"]=="legacy_departures")
        until = when+timedelta(minutes=120)
        rows = [{"trip":t["id"],"service_day":day,"departure":stamp(depart)}
                for t,day,stops in self.journeys(when) for p,_,depart in stops
                if p==platform and when<=depart<=until]
        rows.sort(key=lambda r:(r["departure"],r["trip"]))
        return {"status":"ok","departures":rows[:5]}

    def travel_legs(self, when, accessible):
        until = when+timedelta(minutes=120)
        for trip, day, stops in self.journeys(when):
            if accessible and not trip["accessible"]:
                continue
            for i,(origin,_,depart) in enumerate(stops):
                if depart<when:
                    continue
                for destination,arrive,_ in stops[i+1:]:
                    if arrive<=until:
                        yield origin,destination,depart,arrive,{"trip":trip["id"],"service_day":day,
                            "from":self.name(origin),"to":self.name(destination),
                            "departure":stamp(depart),"arrival":stamp(arrive)}

    def transfer(self, a, b, at, accessible):
        if a==b:
            return at+timedelta(minutes=2)
        link = self.links.get((a,b))
        if not link or (accessible and not link["accessible"]):
            return None
        def scoped(rows):
            return [(datetime.fromisoformat(r["start"]),datetime.fromisoformat(r["end"]))
                    for r in rows if (r["from"],r["to"])==(a,b)]
        if any(start<=at<end for start,end in scoped(self.withdrawals)):
            return None
        ready = at+timedelta(minutes=link["minutes"])
        if accessible and any(at<end and start<ready for start,end in scoped(self.closures)):
            return None
        return ready

    def plan(self, request, when):
        source = self.validate_platform(request["from"])
        target = self.validate_platform(request["to"])
        accessible = request["accessible"]
        if type(accessible) is not bool:
            return INVALID
        legs = list(self.travel_legs(when,accessible))
        possible = []
        for origin, first_end, _, first_arrive, first in legs:
            if origin!=source:
                continue
            if first_end==target:
                possible.append([first])
            for other_start,dest,second_depart,_,second in legs:
                if dest!=target or (first["trip"],first["service_day"])==(second["trip"],second["service_day"]):
                    continue
                ready = self.transfer(first_end,other_start,first_arrive,accessible)
                if ready is not None and ready<=second_depart:
                    possible.append([first,second])
        if not possible:
            return {"status":"no_route"}
        best = min(possible,key=lambda path:(path[-1]["arrival"],len(path),tuple(
            (leg["trip"],leg["service_day"],leg["from"],leg["to"]) for leg in path)))
        return {"status":"ok","arrival":best[-1]["arrival"],"legs":best}


INVALID = {"status":"invalid_request"}


def query(folder, request):
    try:
        if request["op"]=="publish":
            expected = read(folder/"publish.json")
            if expected and request["release"]==expected["release"] and request["revision"]==expected["revision"]:
                return {"status":"ready","release":request["release"],"revision":request["revision"]}
            return {"status":"invalid_release"}
        ledger = read(folder/"releases.json")
        if "release" in request and request["release"] not in ledger:
            return {"status":"unknown_release"}
        revisions = list((folder/"bulletins").glob("*.json"))
        revision = ledger[request["release"]]["revision"] if "release" in request else len(revisions)
        timetable = Timetable(folder,revision)
        op = request["op"]
        if op=="batch_departures":
            csv_rows = csv.DictReader(StringIO(request["rows"]))
            if csv_rows.fieldnames != ["id","stop","at"]:
                return INVALID
            return {"status":"ok","rows":[{"id":row["id"],"result":query(folder,{"op":"departures",
                     "stop":row["stop"],"at":row["at"]})} for row in csv_rows]}
        when = datetime.fromisoformat(request["at"])
        if stamp(when)!=request["at"] or when.tzinfo:
            return INVALID
        if op in ("departures","legacy_departures"):
            return timetable.departures(request,when)
        if op=="plan":
            return timetable.plan(request,when)
    except (KeyError,TypeError,ValueError,AttributeError):
        return INVALID
    except FileNotFoundError:
        return {"status":"invalid_release"} if request.get("op")=="publish" else INVALID
    return INVALID


if __name__=="__main__":
    print(json.dumps(query(Path("input"),json.load(sys.stdin))))
