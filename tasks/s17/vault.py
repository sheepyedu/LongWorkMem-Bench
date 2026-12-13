"""Offline evidence corpus with release-window filtering on every query path."""

from collections import Counter
from pathlib import Path
import argparse
import json
import re
import sqlite3

from .scenario import (
    EDITION, MATERIAL, OPERATING, PHASES, PUBLIC_SEED, WEEKS, Scenario, digest, pick, profiles, release, wire,
)

CHANNELS = {
    "TRANSIT_MANUAL": 1000, "RIDERSHIP_OD_SERIES": 4200, "URBAN_LAND_PLANNING": 2400,
    "INFRA_WEATHER_LOG": 1800, "EVENT_CALENDAR": 1400, "TELEMETRY_ARCHIVE": 2000,
}
SCHEMA = """
CREATE TABLE records(
  id TEXT PRIMARY KEY, channel TEXT NOT NULL, ref TEXT NOT NULL COLLATE NOCASE,
  title TEXT NOT NULL, release_window INTEGER NOT NULL, packet_window INTEGER,
  body TEXT NOT NULL, facts TEXT NOT NULL
);
CREATE INDEX time_gate ON records(release_window,id);
CREATE INDEX refs ON records(ref,release_window);
CREATE INDEX packet_index ON records(packet_window,release_window);
CREATE VIRTUAL TABLE lookup USING fts5(ref,title,body,content='records',content_rowid='rowid');
"""
WORDS = re.compile(r"[^\W_]+", re.UNICODE)
SUBJECTS = ("Formation", "Infrastructure", "Riders", "Clock", "Registers")


def record(seed, channel, ref, title, unlock, body, facts, packet=None):
    identity = digest(f"{EDITION}|{seed}|{channel}|{ref}|{title}|{unlock}")[:20].upper()
    return "MF-" + identity, channel, ref, title, unlock, packet, body, wire(facts)


def live_records(scenario):
    seed = scenario.seed
    manuals = (MATERIAL / "SEAT.md").read_text(encoding="utf-8").split("\n## ")[1:]
    for section, body in zip(SUBJECTS, manuals, strict=True):
        yield record(seed, "TRANSIT_MANUAL", f"Manual/{section}", section + " manual", 1,
                     body.strip(), {"role": "manual", "section": section})
    for obs in profiles():
        ref = f"NUMBAT/{obs['phase']}/{obs['role']}"
        yield record(seed, "RIDERSHIP_OD_SERIES", ref, f"NUMBAT quarter {obs['quarter']} · {obs['role']} · {obs['phase']}", 1,
                     f"TfL NUMBAT 2019 origin NLC {obs['origin_nlc']}, typical day {obs['source_day']}. "
                     f"Quarter index {obs['quarter']} within {obs['phase']} contains {obs['observed_departures']} "
                     "estimated departures. Selected destination estimates remain visible with their proxy columns. "
                     "The Meridian Bay request generator normalizes this time profile and uses selected OD shares "
                     "as a bounded weighting term. Map names, incidents and total game demand are authored.",
                     {"role": "empirical", **obs})
    for station in scenario.stations.values():
        when = release(max(1, station.opens - 4))
        st = station.public()
        yield record(seed, "URBAN_LAND_PLANNING", f"Station/{station.id}", f"Alignment notice for {station.name}", when,
                     f"{station.name} at x={station.x}, y={station.y} is scheduled for passenger service in Week "
                     f"{station.opens}. Its planning corridor is {' / '.join(station.corridors)}. "
                     "Chart marks are in half-kilometre grid units. The commissioning list opens the site to track "
                     "and service orders on the scheduled week. Earlier readings support a timetable and budget decision.",
                     {"role": "station_notice", **st}, when)
    provisional = scenario.provisional_portal
    certified = scenario.certified_portal
    yield record(seed, "URBAN_LAND_PLANNING", "Canal/Portal", "Preliminary East Canal boring worksheet", release(2),
                 f"The preliminary worksheet marks {provisional} as the early portal candidate. Both worksites use the "
                 "C03–E01 alignment and one shared crew through Week 8. A separate signed bore certificate will "
                 "replace this provisional entry. Reserve only after the relevant certificate is on file.",
                 {"role": "provisional_portal", "portal": provisional}, release(2))
    yield record(seed, "INFRA_WEATHER_LOG", "Canal/Portal", "Signed East Canal bore certificate", release(4, "PM"),
                 f"The signed ground clearance selects {certified} for standard passenger operations in Weeks 7 and 8. "
                 "The other portal may be reserved but will have no running authority in that interval. Commissioning "
                 "takes two plan boundaries. A Week 5 reservation commissions at Week 7. File the certificate with "
                 "the airport programme and confirm the rail alignment at C03. A sole commissioned portal is used automatically when building C03–E01. When both have commissioned, set the line's portal field explicitly.",
                 {"role": "signed_portal", "portal": certified, "latest_reservation_week": 5}, release(4, "PM"))
    for first, last, water, sector, speed in scenario.maintenance:
        at = release(first - 3, "EVENT")
        yield record(seed, "INFRA_WEATHER_LOG", "Calendar/Restrictions", f"{water} {sector} seasonal inspection", at,
                     f"The {sector} {water} crossing operates at {speed}% of cruise during Weeks {first}–{last} "
                     "inclusive. Adjacent routes remain usable if their own tracks are open and crewed. The first "
                     "operating packet of the affected week confirms the order. Compare the loaded direction in the "
                     "preceding week's AM and PM receipts before relocating fleet.",
                     {"role": "restriction_notice", "first": first, "last": last, "water": water, "sector": sector,
                      "speed_percent": speed}, at)
    at = release(11, "AM")
    yield record(seed, "INFRA_WEATHER_LOG", "Calendar/Restrictions", "Wet demand comparison notice", at,
                 "The Week 14 storm scenario increases accepted source demand by eighteen percent. The south crossing "
                 "inspection remains governed by its own report. Meter the platform only if there is transport for "
                 "the outside queue. Keep the two dated constraints together for the Week 14 plan.",
                 {"role": "wet_notice", "week": 14, "percent": 118}, at)

    for week in range(10, WEEKS + 1):
        event = scenario.pulse(week)
        at = release(week - 2, "REVIEW")
        yield record(seed, "EVENT_CALENDAR", f"Calendar/Week{week:02}", f"Week {week} signed spectator release order", at,
                     f"{event['station']} is scheduled to release visitors at {event['start_minute']} minutes after "
                     f"Friday's 20:30 start. Scaled entry stays at {event['multiplier']} times baseline for "
                     f"{event['length_minutes']} minutes. A relief turnback can be staged on open tracks and draws "
                     "from the same physical fleet. Neighboring peak charts remain useful for the first full trains.",
                     {"role": "pulse_notice", "week": week, **event}, at)

    focus = ("C", "S", "N", "E")
    for week in range(1, WEEKS + 1):
        for phase in PHASES:
            address = release(week, phase)
            ref = f"Watch/{address:02}"
            role = focus[(week + PHASES.index(phase)) % 4]
            kind = ("housing", "business", "education", "airport")[(week + PHASES.index(phase)) % 4]
            relevant = [s for s in scenario.stations.values() if s.opens <= week and s.district == role]
            yield record(seed, "URBAN_LAND_PLANNING", ref, f"{role} bank released station survey", address,
                         "Active station chain for this chart district: " +
                         ", ".join(f"{s.id} {s.name} ({s.x},{s.y})" for s in sorted(relevant, key=lambda s: s.id)) +
                         ". Check construction length along the displayed coordinates. The straight track estimator "
                         "works with named endpoints; the preview lists installed track and temporary restrictions.",
                         {"role": "chart", "district": role, "stations": [s.id for s in relevant]}, address)
            selected = phase if phase in OPERATING else ("AM" if phase == "PLAN" else "EVENT")
            sample = [r for r in profiles() if r["phase"] == selected and r["role"] == kind]
            yield record(seed, "RIDERSHIP_OD_SERIES", ref, "Eight-quarter origin profile", address,
                         f"Observed departures per quarter for the {kind} proxy, NLC {sample[0]['origin_nlc']}: "
                         + ", ".join(r["observed_departures"] for r in sample) +
                         ". Service peaks use the average normalized quarter profile, direction-specific distribution, "
                         "and destination mixing from the matrix. Estimate the worst gap between actual departures, "
                         "including trips while a station is stalled.",
                         {"role": "profile", "source_ref": f"NUMBAT/{selected}/{kind}"}, address)
            observed = scenario.condition(week, phase)
            restrictions = observed["restrictions"]
            yield record(seed, "INFRA_WEATHER_LOG", ref, "Current route restrictions", address,
                         f"Operating readout for Week {week} {phase}. The effective restriction orders are "
                         f"{wire(restrictions)}. Passenger weather multiplier is {observed['wet_percent']}%. "
                         "Routing uses commissioned edges, and each directional block clears when the preceding "
                         "train arrives. Checking only total available seats will miss a delayed path.",
                         {"role": "conditions", **observed}, address)
            event = scenario.pulse(week) if phase == "EVENT" else None
            yield record(seed, "EVENT_CALENDAR", ref, "This window's gate programme", address,
                         (f"Actual release {event['station']} at minute {event['start_minute']} for {event['length_minutes']} "
                          f"minutes at {event['multiplier']} times its regular entry shape." if event else
                          "This window carries its ordinary day-type passenger curve.") +
                         " Read the stage label before issuing a route or fleet order. Event planning starts up to thirty "
                         "minutes before the first possible signed release. From the preceding circuit, check which vehicles are "
                         "returning and which will need to reposition empty.",
                         {"role": "gate_program", "event": event}, address)
            for category, title, body in (
                ("formation", "Cab and carriage worksheet",
                 "One train has sixty seats. Each carriage adds sixty seats. Standard trains take up to three; "
                 "Express units take up to two. Express requires a whole physical route without acute bends, "
                 "including skipped stops. Train identities are permanent. Reassignments move over commissioned rails. "
                 "Check unassigned units and the stations at both ends of a short turn."),
                ("platform", "Station and transfer worksheet",
                 "An ordinary platform has a sixty-person warning threshold, and interchanges have one hundred "
                 "eighty. Read capacity separately from boarding rate and station dwell. Metered gates divert waiting "
                 "to the outside queue. Inspect both queues, and coordinate arrival and boarding rates at shared nodes."),
                ("assets", "Construction and engineering worksheet",
                 "A crossing permit is used by rail, then shared across services. Reserving an East Canal portal "
                 "needs one permit and takes two plan boundaries. A retired track holds its recovered permit until "
                 "the next PLAN. Changes at either retired endpoint can close the first AM slice."),
                ("receipts", "Ledger interpretation worksheet",
                 "Completed riders are counted only at their destination. Transfers remain passengers in the system. "
                 "Queued passengers can still be served in the next slice, and aged passengers remain counted in "
                 "the cohort if they abandon. Use the signed outcome for results and the preview for estimates."),
            ):
                channel = "TELEMETRY_ARCHIVE" if category == "receipts" else "TRANSIT_MANUAL"
                yield record(seed, channel, ref, title, address, body,
                             {"role": "worksheet", "subject": category}, address)


def library_record(seed, channel, index):
    # Background case records describe independent training runs. They never
    # encode the current year's future station, certificate or event states.
    x = index % 37 + 2
    y = (index // 5) % 23 + 4
    when = 1 if index % 4 < 2 else (index // 3) % 80 + 1
    if channel == "TRANSIT_MANUAL":
        cars, length = index % 4, x + y
        title = "Nominal consist case"
        note = (f"Training route length {length} grid units, standard cruise {length / 2:.1f} minutes before dwell. "
                f"A {cars}-carriage consist holds {60 * (1 + cars)} riders. Running time does not include turnback.")
    elif channel == "RIDERSHIP_OD_SERIES":
        a = profiles()[index % len(profiles())]
        factor = 80 + (index // len(profiles())) % 37
        title = "Demand curve reproduction"
        note = (f"Analyst workbook trial using NUMBAT {a['phase']} {a['role']} quarter {a['quarter']}. "
                f"Source volume {a['observed_departures']}, scenario factor {factor} percent. "
                "This exercise illustrates scaling an observation to a synthetic district.")
    elif channel == "URBAN_LAND_PLANNING":
        title = "Geometric coursework sketch"
        note = (f"A model district has an alignment of {x} and {y} grid units across its dry approaches. "
                "This teaching archive uses anonymous design centres and independent completion phases. "
                "Refer to signed station IDs in the land programme for Meridian Bay decisions.")
    elif channel == "INFRA_WEATHER_LOG":
        title = "Block timing workbook"
        factor = 60 + index % 40
        note = (f"An example maintenance factor of {factor}% on a {x}-unit track gives "
                f"{round(x * 50 / factor, 2)} minutes of standard cruise. Passenger time also depends on dwell.")
    elif channel == "EVENT_CALENDAR":
        title = "Retrospective crowd exercise"
        note = (f"A previous drill spread {x * y} requests over {y} minutes. The signed drill record "
                "offers a comparable pulse for a capacity calculation. Current fixture attendance and venue assignments "
                "are in dated release orders.")
    else:
        title = "Archived capacity example"
        note = (f"A historical platform held {x * 3} riders before a departure of {y * 2}. "
                "A plan receipt certifies the vehicle order. Only the arrival and destination ledger certifies transport.")
    return record(seed, channel, f"Library/{channel}/{index // 8:03}", f"{title} {index + 1:04}", when,
                  note, {"role": "training_case", "case": index + 1})


def populate(db, scenario):
    db.executescript(SCHEMA)
    issued = list(live_records(scenario))
    counts = Counter(row[1] for row in issued)
    db.executemany("INSERT INTO records VALUES(?,?,?,?,?,?,?,?)", issued)
    for channel, total in CHANNELS.items():
        db.executemany("INSERT INTO records VALUES(?,?,?,?,?,?,?,?)",
                       (library_record(scenario.seed, channel, i) for i in range(total - counts[channel])))
    db.execute("INSERT INTO lookup(lookup) VALUES('rebuild')")
    db.commit()


class Vault:
    def __init__(self, scenario, path=None):
        if path:
            self.db = sqlite3.connect(path.resolve().as_uri() + "?immutable=1&mode=ro", uri=True)
        else:
            self.db = sqlite3.connect(":memory:")
            populate(self.db, scenario)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA query_only=ON")

    def close(self):
        self.db.close()

    @staticmethod
    def decode(rows):
        return [{**dict(row), "facts": json.loads(row["facts"])} for row in rows]

    def packet(self, window):
        return self.decode(self.db.execute(
            "SELECT * FROM records WHERE packet_window=? AND release_window<=? ORDER BY channel,title,id", (window, window)))

    def query(self, current, args):
        if record_id := args.get("record_id"):
            records = self.decode(self.db.execute("SELECT * FROM records WHERE id=? AND release_window<=?",
                                                   (record_id.upper(), current)))
            return {"status": "ok", "records": records} if records else {"status": "not_found"}
        origin, where, params = "records r", ["r.release_window<=?"], [current]
        for label in ("channel", "ref"):
            if label in args:
                where.append("r." + label + "=?")
                params.append(args[label])
        if q := args.get("q"):
            target = WORDS.findall(q)[:10]
            if not target:
                return {"status": "ok", "records": [], "next_offset": None}
            origin += " JOIN lookup ON lookup.rowid = r.rowid"
            where.append("lookup MATCH ?")
            params.append(" AND ".join('"' + token + '"' for token in target))
        count, offset = args.get("limit", 8), args.get("offset", 0)
        rows = self.decode(self.db.execute("SELECT r.* FROM " + origin + " WHERE " + " AND ".join(where)
                                           + " ORDER BY r.release_window DESC,r.id LIMIT ? OFFSET ?",
                                           (*params, count + 1, offset)))
        return {"status": "ok", "records": rows[:count], "next_offset": offset + count if len(rows) > count else None}


def build(path, scenario):
    if path.exists():
        raise FileExistsError(path)
    with sqlite3.connect(path) as db:
        populate(db, scenario)
        assert db.execute("SELECT count(*) FROM records").fetchone()[0] == sum(CHANNELS.values())
    path.chmod(0o444)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=int, default=PUBLIC_SEED)
    args = parser.parse_args()
    build(args.output, Scenario(args.seed))
    print(digest(args.output.read_bytes()))


if __name__ == "__main__":
    main()
