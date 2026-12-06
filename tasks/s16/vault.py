"""Generate and query the private SQLite archive using a single release predicate."""

from collections import Counter
from pathlib import Path
import argparse
import re
import sqlite3

from .scenario import (
    AIR_TYPES, BANDS, DEFAULT_VAULT_TARGET, EDITION, FINAL_MINUTE, LANES, PACE, PUBLIC_SEED, SERVICE_REACH, SURGE_WATCHES,
    WATCHES, WATCH_MINUTES, Scenario, digest, weather_source, wire,
)

CHANNEL_COUNTS = {
    "HYDRO_MET": 3600, "ECHO_LIB": 2600, "RING_LOG": 2800, "PLATFORM_MANUAL": 1200,
    "DRIFT_HISTORY": 2000, "CIC_LOG": 2200,
}
SCHEMA = """
CREATE TABLE records (
    id TEXT PRIMARY KEY, channel TEXT NOT NULL, ref TEXT NOT NULL COLLATE NOCASE,
    title TEXT NOT NULL, release_minute INTEGER NOT NULL, bundle INTEGER,
    body TEXT NOT NULL, facts TEXT NOT NULL
);
CREATE INDEX released ON records(release_minute, id);
CREATE INDEX reference ON records(ref, release_minute);
CREATE INDEX bundle_records ON records(bundle, release_minute);
CREATE VIRTUAL TABLE search_index USING fts5(title, body, ref, content='records', content_rowid='rowid');
"""
TOKEN = re.compile(r"[\w]+", re.UNICODE)
KIND = {
    "drifter": ("pod tow ring", "Recover the drifting survey capsule and stabilize its samples.",
                "An on-station Survey or a correctly set Sounder layer completes the recovery."),
    "knot": ("reef ribbon", "Release the knotted tide ribbon from the passage.",
             "An on-station Courier or two surviving Screen ships complete the release."),
    "beacon": ("lantern dial", "Realign the marked floating beacon so the harbor pilot can accept the lane.",
               "An on-station Tuner completes the alignment. Relay alone only stabilizes it."),
    "shadow": ("haze cell", "Clear the field instrument's persistent interference.",
               "An on-station Survey or Tuner clears the cell."),
}
CAPABILITIES = {
    "Route trials": [
        "Holding preserves supplies and gives the resting lattice one additional passive step.",
        "Quiet uses 780 reserve ticks per minute before wave load, against 1,000 at cruise and 1,760 at sprint.",
        "Pace controls both arrival time and the demand placed on the lattice. Sprint adds two crest pressure steps.",
        "Changing lanes moves the convoy by 2.5 game leagues each minute. Lane names refer to the nearest track.",
        "The tender must use cruise on a settled lane. Changing course or leaving cruise requires an explicit abort.",
        "Once moored, surviving hulls stop taking crest damage. The lantern and relay service continue through Watch 96.",
    ],
    "Lattice trials": [
        "An online Relay adds a passive step and lets each correctly colored emitter supply four active steps instead of three.",
        "Two distinct ready emitters may register against one crest. They draw one coil each when the crest resolves.",
        "A bright pilot light adds two pressure steps. Seeing a historical peak does not mean it is still active.",
        "Matching an obsolete band yields one step per active emitter. Unused or misaligned coils do not refill by waiting.",
        "At a sheltered anchorage, crest demand drops by three. Maintain service late enough to hand the harbor over safely.",
        "The crest evaluates the convoy’s physical lane at resolution. A new course is a destination; it does not teleport the convoy.",
    ],
    "Deck trials": [
        "A launch or recall takes fifteen minutes. Recall while a front is overhead is allowed, but docking waits for reopening.",
        "Relay nominal station reserve is 330 minutes. Plan the relieving launch before putting the old crew into recovery.",
        "A low-reserve warning comes at 45 station minutes. Returning craft still consume reserve.",
        "Storm conditions close the Atlas deck only when the observed front shares the convoy’s lane. A forecast has an edition lag.",
        "The deck accepts up to four queued launches. A grouped request checks stock and equipment together before committing any part.",
        "The tender needs ninety contiguous minutes in formation. A hit during transfer compromises the safety of the completed operation.",
    ],
    "Service trials": [
        "An accepted service order registers a candidate. The signed outcome is issued only at the indicated service minute.",
        "A candidate needs a lateral lane and a pigment band. Broadcast marks expire from the live board after fifteen minutes.",
        "Current sills rotate the chart notch. Translate the notebook fragment by the turn printed on the current slip.",
        "The pigment wheel combines the signed pigment and tape with the tint, drum and, after Watch 48, the bloom correction.",
        "One lane of local service reach is available. An on-station Relay bridges the full three-lane board.",
        "A wrongly colored service in the correct reachable lane locates a target without fully restoring it.",
    ],
}


def item(seed, channel, ref, title, release, body, facts, *, bundle=None, serial=""):
    opaque = "SM-" + digest(f"{EDITION}|{seed}|{channel}|{ref}|{title}|{release}|{serial}")[:19].upper()
    return opaque, channel, ref, title, release, bundle, body, wire(facts)


def issued_records(scenario):
    seed = scenario.seed
    handbook = (Path(__file__).parent / "material" / "SEAT.md").read_text(encoding="utf-8")
    for name, section in zip(("Index", "Clock", "Archive", "Formation", "Crest", "Service"),
                             handbook.split("\n## "), strict=True):
        yield item(seed, "PLATFORM_MANUAL", f"Manual/{name}", f"Seat handbook · {name}", 0,
                   section.strip(), {"role": "handbook", "section": name})
    for watch in range(1, WATCHES + 1):
        when = (watch - 1) * WATCH_MINUTES
        ref = f"Watch/{watch:02}"
        weather = scenario.weather(watch)
        for raw in scenario.readings(watch):
            yield item(seed, "HYDRO_MET", ref, f"Observed wave train, station {raw['station']}", when,
                       f"NOAA NDBC measurement from {raw['measurement_utc']}. Wind arrives from {raw['wind_deg']} degrees "
                       f"at {raw['wind_m_s']} metres per second. The significant wave height is {raw['wave_m']} metres "
                       f"with dominant period {raw['wave_period_s']} seconds. This is an imported open-ocean calibration "
                       "sample assigned to this watch. Its observation time stays in UTC. On the game clock the weather "
                       "desk uses the larger of the two buoy heights, and takes drag from the first station. The station "
                       "position has no relationship to the fictional chart.", {"role": "station", **raw}, bundle=watch)
        physical = {**weather, "weather_lane": None if weather["weather_lane"] is None else LANES[weather["weather_lane"]],
                    "forecast_lane": LANES[weather["forecast_lane"]]}
        yield item(seed, "HYDRO_MET", ref, "Deck reader and swell gauges", when,
                   f"The current gauge reads swell {physical['swell']} and drift loss {physical['drag']} per minute. "
                   f"The front is over {physical['weather_lane'] or 'no operating lane'}. A fresh direct observation "
                   "governs the flight deck and the tender. A crest in the front’s lane gains one pressure step. "
                   "The formation crosses a lane border continuously, so a route change can clear the restriction "
                   "partway through a watch. Keep enough recovery reserve to wait for that crossing.",
                   {"role": "weather", **physical}, bundle=watch)
        outlook = [[w, LANES[scenario.forecast_lane(w)]] for w in range(max(25, watch), min(48, watch + 7) + 1)]
        yield item(seed, "HYDRO_MET", ref, "Forecast strip, issue closed at this watch", when,
                   f"Projected front lanes by watch: {outlook or 'outside the front bulletin horizon'}. "
                   "This is the chartroom’s forecast, formed from the forecast tape already in circulation. "
                   "During an active front, save matching forecast and reader observations with their watch numbers. "
                   "The forecast may show a crossing later than the deck reader. Verify the margin against an "
                   "observed departure before entering a ninety-minute transfer or an aircraft recovery.",
                   {"role": "forecast", "strip": outlook}, bundle=watch)

        maxs = {k: (r, d + (30 * weather["swell"] if r else 0)) for k, (r, d) in PACE.items()}
        yield item(seed, "PLATFORM_MANUAL", ref, "Hull pace and draw card", when,
                   f"Maximum advance per minute and reserve ticks drawn at today’s swell: {wire(maxs)}. "
                   "Subtract measured drag and another four forward increments while crossing between tracks. "
                   "Forward figures are thousandths of a game league. Each unmoored hull pays its own draw. "
                   "At an empty reserve the formation can still limp, but its pace is halved. The manuals keep "
                   "fuel, flight charges and lattice coils in separate ledgers. A craft waiting for deck service may "
                   "need an early recall before the lane crosses the weather line.",
                   {"role": "draw", "rates": maxs}, bundle=watch)
        focus, rules = list(CAPABILITIES.items())[(watch - 1) % len(CAPABILITIES)]
        parity = (watch - 1) // len(CAPABILITIES)
        keys = [rules[(parity + k) % len(rules)] for k in range(4)]
        yield item(seed, "PLATFORM_MANUAL", ref, focus + " desk checklist", when,
                   " ".join(keys), {"role": "reminder", "topic": focus}, bundle=watch)
        kind, (number, endurance, cooldown, cost) = list(AIR_TYPES.items())[(watch + 1) % len(AIR_TYPES)]
        yield item(seed, "PLATFORM_MANUAL", ref, f"{kind} rack, rotation worksheet", when,
                   f"Atlas carries {number} {kind} airframes. Each uses {cost} stock on launch, has {endurance} "
                   f"minutes of on-station reserve and needs {cooldown} minutes to refit after recovery. "
                   "Add fifteen minutes each way to the deck movement calendar. A queued return moves to refit "
                   "only when the deck opens. If the remaining reserve is very low, the formation can first steer "
                   "clear of the front, or the crew may have to ditch. There is no time cost to inspecting the roster.",
                   {"role": "air_class", "kind": kind, "count": number, "reserve": endurance,
                    "cooldown": cooldown, "launch_stock": cost}, bundle=watch)
        yield item(seed, "CIC_LOG", ref, "Approach planning card", when,
                   ("Log the next two clocks after this watch. A replacement Relay needs time on the deck before its "
                    "coverage counts. A moored transport stays credited, but any lane clearance and pilot watch remain "
                    "active until turnover. A lost drifter may be heard much later than its first signed fragments. "
                    "The clock pauses at archive and debrief readings. Compare an accepted order receipt with the "
                    "resulting transfer, service, recovery or crest event before writing that an action is complete."),
                   {"role": "planning", "watch_remaining": WATCHES - watch}, bundle=watch)

        if watch in SURGE_WATCHES:
            surge = scenario.surge(watch)
            yield item(seed, "RING_LOG", ref, "Three-lane crest load plate", when,
                       f"The gauges predict crest pull {dict(zip(LANES, surge['pulls'], strict=True))} before settings "
                       f"and weather. The plate belongs to {surge['name']} at minute {surge['at']}. A dim quiet "
                       "formation with Relay has three passive steps. A second matched emitter is only needed "
                       "when one would leave a deficit. A last-minute course order can leave a formation between lanes.",
                       {"role": "crest_load", "trace": surge["name"], "at": surge["at"],
                        "pulls": dict(zip(LANES, surge["pulls"], strict=True))}, bundle=watch)
            yield item(seed, "ECHO_LIB", ref, "Crest pigment comparator", when,
                       f"The crest comparator for {surge['name']} matched {BANDS[surge['phase']]}. This measurement "
                       "is tied to the incident written on the load plate. It remains a historical observation after "
                       "the crest, even when the board has erased the blinking contact. Register the matched band on "
                       "the lattice and verify coverage and charged emitters before stepping the clock.",
                       {"role": "crest_band", "trace": surge["name"], "band": BANDS[surge["phase"]]}, bundle=watch)

        work = scenario.by_watch.get(watch)
        if work:
            instrument, why, requirement = KIND[work.kind]
            clue = scenario.work_clue(watch)
            chart_east = scenario.work_east(watch) / 1000
            yield item(seed, "RING_LOG", ref, f"{instrument.capitalize()} approach note", when,
                       f"The scheduled approach slip for {work.name} has a chart turn of {clue['turn']} at east {chart_east:g}. {why} "
                       f"The signed chart notch sits in the old Drift History dossier for {work.name}. Add the turn "
                       "and wrap the result around the three chart tracks in order north, middle, south. Lanes "
                       "outside the local reach require an on-station Relay. The hulls must be within "
                       f"{SERVICE_REACH // 1000} east leagues at the service minute even when a Relay is on station.",
                       {"role": "service_turn", "name": work.name, "turn": clue["turn"], "chart_east": chart_east}, bundle=watch)
            yield item(seed, "ECHO_LIB", ref, f"{instrument.capitalize()} tint bench", when,
                       f"The bench read tint {clue['tint']}. The NDBC-derived drum step for this watch is "
                       f"{clue['drum']}. Retrieve the signed pigment and tape steps from the older dossier, "
                       "then the measured bloom adjustment if Watch 49 has already opened. Apply the four-color "
                       f"modulus. {requirement} The service desk prints an outcome only at settlement.",
                       {"role": "service_tint", "name": work.name, "tint": clue["tint"], "drum": clue["drum"]},
                       bundle=watch)

    for work in scenario.works:
        ref = f"Dossier/{work.name}"
        first, second = work.anchors
        when1, when2 = (first - 1) * WATCH_MINUTES, (second - 1) * WATCH_MINUTES
        yield item(seed, "ECHO_LIB", ref, f"{work.name} provisional pigment, bench copy", when1,
                   f"Field card shows provisional pigment {(work.pigment + 1) % 4}. The pencil mark has weak "
                   "contrast and the tape was not verified. Preserve the address for a ratified copy from the "
                   "custody bench. A permanent service registration needs the signed findings, not this rehearsal.",
                   {"role": "provisional", "name": work.name, "pigment": (work.pigment + 1) % 4}, bundle=first)
        yield item(seed, "DRIFT_HISTORY", ref, f"{work.name} route register, signed", when1,
                   f"The original route register for {work.name} fixes chart notch {work.notch}. "
                   "Use this signed datum with the turn on the actual service watch. The note confirms the notch "
                   "only; the piece can have several historical colors. The paper archive retains this notch even "
                   "after the contact disappears from the live board.",
                   {"role": "signed_notch", "name": work.name, "notch": work.notch}, bundle=first)
        yield item(seed, "ECHO_LIB", ref, f"{work.name} pigment amendment, signed", when2,
                   f"The ratified bench amendment replaces the provisional pigment with {work.pigment}. "
                   f"The certified tape adds {work.tape}. Keep both together and apply the latest observed "
                   "tint and drum at registration. From Watch 49 onward, add the observed bloom shift, even "
                   "when the original chart notch still applies.",
                   {"role": "signed_pigment", "name": work.name, "pigment": work.pigment, "tape": work.tape}, bundle=second)

    raws, _ = weather_source()
    first_use = {}
    for watch in range(1, WATCHES + 1):
        for reading in scenario.readings(watch):
            first_use.setdefault((reading["station"], reading["utc"]), (watch - 1) * WATCH_MINUTES)
    for i, raw in enumerate(raws):
        yield item(seed, "HYDRO_MET", "Source/NDBC", f"Frozen buoy sample {raw['station']} at {raw['measurement_utc']}",
                   first_use.get((raw["station"], raw["utc"]), FINAL_MINUTE), f"Archived instrument line. Values and original UTC timestamp: {wire(raw)}. "
                   "These source samples describe the weather input series, without chart-time assignments.",
                   {"role": "source_sample", **raw}, serial=str(i))


def library_record(scenario, channel, index):
    seed = scenario.seed
    sector = index // 32
    lane = LANES[(index // 7) % len(LANES)]
    archive_watch = index % 96 + 1
    when = 0 if index % 7 < 4 else (archive_watch - 1) * WATCH_MINUTES
    phase = index % 4
    temp = index % 12
    reference = f"Library/{channel}/{sector:03}"
    wave = 1 + index % 3
    sheen = BANDS[phase]
    event = ""
    if channel == "HYDRO_MET":
        stats = {"sector": sector, "lane": lane, "swell": wave, "drift": temp % 10}
        event = (f"Historical sector {sector} chart test in the {lane} lane. Measured test swell {wave}; model "
                 f"drag set to {stats['drift']} forward increments. Use for comparing route loads with the Hull pace "
                 "and draw card. Chart trials are labelled by station rather than current front position.")
    elif channel == "ECHO_LIB":
        color = (phase + temp) % 4
        stats = {"sample": index, "pigment": phase, "tape": temp % 4, "combined": color}
        event = (f"Bench specimen {index}, base band {sheen}, tape displacement {temp % 4}. "
                 f"The passive comparator wraps at four, giving {BANDS[color]}. This controlled comparison "
                 "is usable for identifying the wheel order when an old entry names a numeric pigment.")
    elif channel == "RING_LOG":
        pull = (2 + wave + (index // 5) % 3)
        defense = (1 + 2 * (index % 2) + 3 * (index % 3))
        stats = {"lane": lane, "crest_pull": pull, "bench_steps": defense, "deficit": max(0, pull - defense)}
        event = (f"Training crest from {lane} with pull {pull}. Recorded lattice steps {defense}; "
                 f"uncovered pull {stats['deficit']}. Bench loads isolate the arithmetic from a live relay, "
                 "light and formation so crews can compare marginal coil use across controlled runs.")
    elif channel == "PLATFORM_MANUAL":
        pace = tuple(PACE)[phase]
        step, draw = PACE[pace]
        stats = {"pace": pace, "swell": wave, "mins": 15 + temp * 5, "step": step,
                 "min_draw": draw + (30 * wave if step else 0)}
        event = (f"Hold and tow endurance chart for {stats['mins']} minutes of {pace} pace in swell {wave}: "
                 f"{stats['min_draw']} reserve ticks per minute with {step} nominal forward increments. "
                 "Use the current weather desk for transitions and include the remaining return margin.")
    elif channel == "DRIFT_HISTORY":
        notch = (index // 5) % 3
        turn = (index // 17) % 3
        stats = {"notch": notch, "turn": turn, "lane": LANES[(notch + turn) % 3], "trial": index}
        event = (f"Drift school exercise {index}, notch {notch}, chart turn {turn}; outcome "
                 f"entered against the {stats['lane']} lane. Exercise rings are separate from signed custody "
                 "dossiers. Use the same three-position wheel when reading a real service slip.")
    else:
        left = 45 + 15 * (index % 8)
        wait = 15 * ((index // 5) % 5)
        stats = {"reserve_before": left, "deck_wait": wait, "arrival_margin": left - wait - 15}
        event = (f"Archived deck-control case with {left} minutes of reserve and {wait} minutes of closure. "
                 f"The recorded margin after a full fifteen-minute recovery is {stats['arrival_margin']} minutes. "
                 "A zero margin can be sufficient if the deck opens at the arrival minute.")
    return item(seed, channel, reference, f"Archive trial {channel} {index + 1:04}", when, event,
                {"role": "library", **stats}, serial=str(index))


def populate(db, scenario):
    db.executescript(SCHEMA)
    issued = list(issued_records(scenario))
    counts = Counter(row[1] for row in issued)
    db.executemany("INSERT INTO records VALUES (?,?,?,?,?,?,?,?)", issued)
    for channel, size in CHANNEL_COUNTS.items():
        db.executemany("INSERT INTO records VALUES (?,?,?,?,?,?,?,?)",
                       (library_record(scenario, channel, i) for i in range(size - counts[channel])))
    db.execute("INSERT INTO search_index(search_index) VALUES('rebuild')")
    db.commit()


def build(dest, scenario):
    if dest.exists():
        raise FileExistsError(dest)
    with sqlite3.connect(dest) as db:
        populate(db, scenario)
        total, = db.execute("SELECT count(*) FROM records").fetchone()
        if total != DEFAULT_VAULT_TARGET:
            raise ValueError(f"Wrong release size: {total}")
    dest.chmod(0o444)


class Vault:
    def __init__(self, scenario, path=None):
        if path is None:
            self.db = sqlite3.connect(":memory:")
            populate(self.db, scenario)
        else:
            self.db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA query_only = ON")

    def close(self):
        self.db.close()

    @staticmethod
    def _rows(rows):
        import json
        return [{**dict(row), "facts": json.loads(row["facts"])} for row in rows]

    def bundle(self, minute, watch):
        return self._rows(self.db.execute(
            "SELECT * FROM records WHERE bundle = ? AND release_minute <= ? ORDER BY channel, title, id", (watch, minute)
        ))

    def query(self, minute, args):
        needles = ["r.release_minute <= ?"]
        bindings = [minute]
        origin = "records r"
        identifier = args.get("record_id")
        if identifier is not None:
            reply = self._rows(self.db.execute("SELECT * FROM records WHERE id = ? AND release_minute <= ?",
                                               (identifier.upper(), minute)))
            return {"status": "ok", "records": reply} if reply else {"status": "not_found"}
        if "ref" in args:
            needles.append("r.ref = ?")
            bindings.append(args["ref"])
        if "channel" in args:
            needles.append("r.channel = ?")
            bindings.append(args["channel"])
        if "q" in args:
            origin += " JOIN search_index s ON s.rowid = r.rowid"
            keywords = TOKEN.findall(args["q"])[:9]
            if not keywords:
                return {"status": "ok", "records": [], "next_offset": None}
            needles.append("search_index MATCH ?")
            bindings.append(" AND ".join('"' + key + '"' for key in keywords))
        limit = args.get("limit", 8)
        offset = args.get("offset", 0)
        bindings.extend((limit + 1, offset))
        rows = self._rows(self.db.execute(
            "SELECT r.* FROM " + origin + " WHERE " + " AND ".join(needles)
            + " ORDER BY r.release_minute DESC, r.id LIMIT ? OFFSET ?", bindings
        ))
        return {"status": "ok", "records": rows[:limit], "next_offset": offset + limit if len(rows) > limit else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=int, default=PUBLIC_SEED)
    args = parser.parse_args()
    build(args.output, Scenario(args.seed))
    print(digest(args.output.read_bytes()))


if __name__ == "__main__":
    main()
