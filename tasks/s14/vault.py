"""Build the synthetic master, then project only signed records into the searchable desk."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile

from tasks.protocol import PUBLIC_SEED, S14_MATERIAL
from .orders import Invalid, enum, numeric, obj
from .paddock import FILTERS, TABLES, ledger
from .physics import (
    COMPOUNDS,
    COMPONENTS,
    DRIVERS,
    LINES,
    PARTS,
    RIVAL_STYLES,
    TEAMS,
    bench,
    calendar_row,
    circuit,
    lap_reading,
    rival_program,
    setup_default,
)


def compact(v):
    return json.dumps(v, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def digest(v):
    data = json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def band(temp):
    return "hot" if temp >= 37 else "cool" if temp < 30 else "warm"


CHANNELS = list(TABLES)
PREFIX = ("TM", "FA", "RI", "RA", "WX", "RG")
SAMPLES = (
    "lap",
    "age",
    "lap_s",
    "s1",
    "s2",
    "s3",
    "front_core_c",
    "rear_core_c",
    "front_surface_c",
    "rear_surface_c",
    "speed_kph",
    "fuel_kg",
    "gap_s",
    "drs",
    "track_c",
    "water_mm",
    "service_s",
)


def sample(r):
    s1 = round(r["lap_s"] * 0.317, 3)
    s2 = round(r["lap_s"] * 0.377, 3)
    return [
        r["lap"],
        r["age"],
        r["lap_s"],
        s1,
        s2,
        round(r["lap_s"] - s1 - s2, 3),
        *(r[k] for k in SAMPLES[6:16]),
        r.get("service_s", 0.0),
    ]


def practice(t, car, comp, setup, spec, session, pass_no):
    target = (5, 11, 19, 26, 33)[pass_no % 5]
    start = max(1, target - 7)
    rows = []
    for age in range(start, target + 1):
        lap = age + 1
        # Dry controlled long runs, identical fuel and following-gap convention for split-car pairs.
        wx = (round(t.temp + 0.12 * age + (0.5 if session == "FP3" else 0), 2), 0.0, False)
        r = lap_reading(
            t,
            car,
            spec,
            setup,
            comp,
            age,
            lap,
            "Balanced",
            "Balanced",
            "Standard",
            (0.65 if pass_no % 4 == 0 else 4.5),
            [20.0] * 3,
            weather=wx,
        )
        rows.append(sample(r))
    return rows


def release_phase(channel, n):
    if channel == 0:
        session = n // 20
        return 2 if session < 8 else 3 if session < 10 else 4 if session < 13 else 5
    if channel == 1:
        return 1 if n < 30 else 2 if n < 48 else 5
    if channel == 2:
        return 1 if n < 36 else 3 if n < 63 else 4 if n < 90 else 5
    if channel == 3:
        return 2 if n < 24 else 3 if n < 50 else 4 if n < 76 else 5
    if channel == 4:
        return 1 if n < 42 else 2 if n < 56 else 3 if n < 76 else 4 if n < 96 else 5
    return 1 if n < 42 else 2 if n < 52 else 5


RULES = [
    (
        "Parts register",
        "The season allowance per driver is three ICE, three MGU and four gearboxes. A new unit beyond allowance drops its car ten grid places at that meeting. Reusing a previously issued unit does not repeat the drop.",
    ),
    (
        "Classification",
        "Finishers take 25,18,15,12,10,8,6,4,2,1 points. The fastest lap earns one further point only if its author finishes in the top ten. Classified drivers share their points with their constructor.",
    ),
    (
        "Tyre desk",
        "Two different slick compounds must be raced in a dry meeting. A wet race waives the two-slick requirement. Missing the dry declaration adds 30 seconds to race time.",
    ),
    (
        "Cost control",
        "The factory enters the season with 79 million committed. Each million above the 135 million cap costs two constructors' points, rounded up after each meeting. The published account includes all ordered builds.",
    ),
    (
        "Thermal release",
        "An assembly at 75 percent wear loses straight-line performance. At 88 percent wear it retires. A sustained red temperature of 119 C for four consecutive laps also requires immediate retirement.",
    ),
    (
        "Timing equation",
        "Lap time combines chassis and setup, fuel mass, age slope and a quadratic penalty beyond the compound knee, traffic, weather and wear. Compare at like fuel, gap, temperature and specification. DRS is available within one second on a dry green lap.",
    ),
    (
        "Workshop circular",
        "Aero_HighSpeed produces FWing, Aero_LowSpeed produces Susp, Tyre_Thermal produces Floor, PU_Durability produces RWing. Each development level must be researched, manufactured, delivered and fitted separately.",
    ),
    (
        "Race control",
        "Rain contingencies act on measured water; dry-down fires as water crosses back below 0.22 mm. A stop at the end of the crossover lap is possible. Safety car releases shorten pit transit. The second car on an ordered two-car trigger follows one lap later.",
    ),
]


def record(t, ch, n, win):
    car = n % 20
    comp = COMPOUNDS[(n // 20 + car) % 3]
    spec = [0] * 4
    spec[(n // 4) % 4] = (n // 20) % 4
    setup = setup_default(t)
    setup.update(downforce=min(10, max(1, t.wings + n % 3 - 1)), stiffness=t.spring, cooling=2 + n % 3)
    team = TEAMS[car // 2]
    sname = ("survey", "practice", "first_split", "second_split", "classified")[win - 1]
    rid = f"{PREFIX[ch]}-{t.gp:02}-{n + 1:03}"
    title = ""
    case = {}
    measured = None
    if ch == 0:
        block = n // 20
        session = (
            "FP1",
            "FP1",
            "FP2",
            "FP2",
            "FP2",
            "FP2",
            "FP3",
            "qualifying",
            "race_1",
            "race_1",
            "race_2",
            "race_2",
            "race_2",
            "finish",
            "finish",
            "finish",
        )[block]
        sname = session
        title = f"{DRIVERS[car]} {session} stint {block + 1}"
        case.update(
            columns=SAMPLES,
            protocol="Timing lines are seconds; temperatures are degrees C, speeds km/h and water mm. Ordered samples are from one comparison run. The signed observation uses the hardware actually fitted at this meeting.",
            homologation_setup=setup,
            homologation_spec=dict(zip(PARTS, spec)),
            control_compound=comp,
            control_samples=practice(t, car, comp, setup, spec, session, block)[:: 2 + block % 4],
            split_comment="Compare the late sector cost after removing the changing fuel load. A car tucked inside one second may gain on the straight and lose in the fast sequence.",
        )
        measured = {"type": "timing", "car": car, "block": block}
    elif ch == 1:
        car = 8 + n % 2
        team = TEAMS[4]
        line = n % 4
        title = f"{PARTS[line]} {'tunnel sweep' if win == 1 else 'correlation and strip inspection'} {n // 4 + 1}"
        rows = []
        for version in range(1, 9):
            probe = [0] * 4
            probe[line] = version
            predicted, actual, heat = bench(t, probe)
            rows.append(
                [
                    version,
                    round(predicted, 3),
                    round(221 + predicted * 26, 2),
                    round(12.8 - predicted * 0.7, 3),
                    *([round(actual, 3), round(heat, 3)] if win == 5 else []),
                ]
            )
        case.update(
            line=LINES[line],
            assembly=PARTS[line],
            quote_million=2.5,
            tunnel_hours=18,
            build_lead_gp=2 if line == 0 else 1,
            instrument=f"rake {n % 9 + 1} / load cell {n % 7 + 1}",
            columns=["version", "tunnel_lap_gain_s", "load_index", "drag_index"]
            + (["track_lap_gain_s", "rear_delta_c"] if win == 5 else []),
            sweep=rows,
            procedure="Runs share the same suspension ride height and rear brake duct opening. Read the on-track comparison only after scrutineering signs the teardown. Cross-check fuel-corrected timing sectors and the rear thermal trace before authorising production.",
        )
        measured = {"type": "factory", "car": 8 + n % 2, "line": line}
        case["tunnel_instrument_channels"] = [
            "run",
            "airspeed_mps",
            "yaw_deg",
            "ride_height_mm",
            "load_n",
            "drag_n",
            "duct_inlet_c",
            "duct_exit_c",
        ]
        case["tunnel_instrument_samples"] = [
            [
                v,
                round(43.0 + 2.6 * v + 0.12 * (n % 9), 2),
                round((v % 5 - 2) * 0.45, 2),
                round(28.4 + (n % 5) * 0.2 - v * 0.04, 2),
                round((43.0 + 2.6 * v) ** 2 * (1.22 + 0.012 * line) + 0.8 * n, 2),
                round((43.0 + 2.6 * v) ** 2 * (0.31 + 0.002 * line), 2),
                round(19.0 + 0.17 * (n % 11) + v * 0.06, 2),
                round(24.9 + 0.24 * (n % 11) + v * 0.125 + line * 0.3, 2),
            ]
            for v in range(1, 17 + n % 9)
        ]
        case["engineering_mail"] = {
            "from": "Meridian correlation desk",
            "to": "track engineer",
            "subject": f"{PARTS[line]} yaw sweep at {t.name}",
            "body": "The load cell was zeroed at the first ride height. Compare measurements at equal yaw and airspeed. A larger load figure can coexist with extra drag. Track timing and the rear temperature trace are the independent checks when the car returns.",
        }
    elif ch == 2:
        idx = n % 9
        idx += idx >= 4
        team = TEAMS[idx]
        car = idx * 2 + n % 2
        title = f"{team} public upgrade ledger and pit lane camera {n // 9 + 1}"
        style = RIVAL_STYLES[idx]
        stock, committed, hours = rival_program(t.gp, idx)
        case.update(
            car=DRIVERS[car],
            entry=team,
            department=["chassis", "gearbox", "strategy"][n % 3],
            committed_million=committed,
            cap_million=135,
            available_wind_hours=hours,
            build_route=PARTS[idx % 4],
            declared_versions=dict(zip(PARTS, stock)),
            service_cycle_meetings=5 + int(idx % 3 == 0),
            camera_log=[
                [
                    f"test {k + 1}",
                    round(t.pit + 0.24 * (k - 2) + idx * 0.06, 2),
                    ("blankets attached" if style == "feint" and k % 2 else "front jack set"),
                    "practice roll-out only" if style == "feint" and k % 2 else "wheel change",
                ]
                for k in range(5)
            ],
            scout_note="Technicians identify a committed stop by the separated tyre cart and front jack. Rivals can bring screens onto the apron without moving the cart. Compare their prior classified stops with the camera timestamps.",
        )
        measured = {"type": "rival", "car": car}
        case["winter_box_studies"] = {
            "columns": [
                "run",
                "pit_entry_kph",
                "jack_up_s",
                "wheel_release_s",
                "lane_transit_s",
                "traffic_margin_s",
            ],
            "samples": [
                [
                    i,
                    round(76 + idx * 0.3 + i * 0.12, 2),
                    round(0.64 + i * 0.012, 3),
                    round(2.18 + idx * 0.018 + i * 0.016, 3),
                    round(t.pit - 2.42 + 0.06 * i, 3),
                    round(t.passing + 0.11 * (i % 3), 3),
                ]
                for i in range(1, 10 + n % 4)
            ],
        }
        case["rejoin_trial"] = {
            "fuel_kg": round(12.0 + 0.47 * n, 2),
            "surface_c": t.temp,
            "entry_gap_s": round(1.1 + 0.105 * (n % 23), 3),
            "delta_after_service_s": round(t.base * 0.011 + t.pit + 0.0035 * n * t.abrasion, 3),
        }
    elif ch == 3:
        title = f"{DRIVERS[car]} engineering channel {sname} exchange {n // 20 + 1}"
        case.update(
            frequency=f"engineering {car + 1}",
            corners=[3 + n % 4, 7 + n % 5, 12 + n % 3],
            transcript=[
                [
                    "engineer",
                    f"Comparison programme {n // 20 + 1}. Confirm the balance in the {t.kind} section on {comp}.",
                ],
                [
                    "driver",
                    (
                        "Rear moves first at turn-in; release the brake before picking up drive."
                        if car % 2 == 0
                        else "Front holds the entry; I can extend if the rear surface stays under control."
                    ),
                ],
                [
                    "engineer",
                    f"Use the {setup['cooling']} duct position on this test. Line up your next sample at a matched fuel mass and avoid a tow through the speed trap.",
                ],
                [
                    "driver",
                    "Copy. Record the core and surface separately; the outside shoulder changes before the axle average.",
                ],
            ],
            tyre_screen=[
                [k, round(t.temp + 51 + 0.81 * k + car * 0.09, 2), round(t.temp + 54 + 0.89 * k, 2)]
                for k in range(3, 22, 3)
            ],
        )
        measured = {"type": "radio", "car": car}
        case["engineer_readback"] = {
            "comparison_car": DRIVERS[car ^ 1],
            "tyre": comp,
            "duct_position": setup["cooling"],
            "sample_fuel_kg": round(9.4 + 0.51 * n, 2),
            "fuel_corrected_sector_s": round(t.base * 0.377 + 0.011 * n * t.abrasion, 3),
            "observations": [
                f"At sector {q + 1} the comparison surface reading was {round(t.temp + 49 + 0.62 * n % 8 + 1.7 * q, 1)} C. Use the same outlet and entry speed for the return run."
                for q in range(3)
            ],
        }
    elif ch == 4:
        title = f"{t.name} sector weather and surface survey {n + 1}"
        case.update(
            **calendar_row(t),
            abrasion=t.abrasion,
            survey_point=f"loop {n % 11 + 1}",
            setup_wing_index=t.wings,
            spring_index=t.spring,
            seasonal_ground_c=t.temp,
            sectors=[
                [
                    k + 1,
                    round(t.abrasion * (0.94 + 0.02 * k), 3),
                    round(t.temp + 0.26 * k + 0.1 * (n % 7), 2),
                    round(t.passing + 0.03 * (k % 3), 2),
                    round(0.40 + 0.07 * k, 2),
                ]
                for k in range(9)
            ],
            columns=[
                "microsector",
                "rubber_abrasion",
                "surface_c",
                "passing_delta_s",
                "rubber_gain_index",
            ],
            forecaster="Temperatures are surface readings, not ambient. High water depth lengthens dry-tyre braking and eventually overloads intermediate grooves. Check the radar band again after each timing freeze.",
        )
        measured = {"type": "radar"}
        case["survey_wind_mps"] = [round(1.8 + 0.07 * (n % 13) + 0.12 * (i % 5), 2) for i in range(12)]
        case["track_probe_offsets_minutes"] = list(range(0, 60, 5))
    else:
        title, text = RULES[n % len(RULES)]
        if n == 0 and t.gp in (8, 13):
            title, text = (
                (
                    "TD-Flex",
                    "Effective now: a front wing above setting 8 requires a braced load test or a three-place grid drop.",
                )
                if t.gp == 8
                else (
                    "TD-Pressure",
                    "Effective now: minimum running pressure increases by 1.5 psi to 21.5 psi. A car below the minimum receives a 15-second classification adjustment.",
                )
            )
        case.update(
            title=title,
            notice=text,
            docket=f"series/{t.gp:02}/{n:03}",
            audit_checklist=[
                "Match the transponder to its driver and meeting before releasing the signed sheet.",
                "Reconcile the time on track with the workshop issue register; carry the prior issued serial forward when it returns to service.",
            ],
            winter_test_day=1 + n % 3,
            winter_reference=dict(
                circuit_type=t.kind,
                compound=comp,
                setup=setup,
                columns=["age", "lap_s", "rear_core_c", "fuel_kg"],
                samples=[
                    [r[1], r[2], r[7], r[11]]
                    for r in practice(t, car, comp, setup, spec, "winter", n % 5)
                ],
            ),
        )
        measured = {"type": "register", "car": car}
        case["winter_crosscheck"] = {
            "source": "three-day preseason rig, independent fuel-flow line",
            "columns": ["tyre_age", "fuel_kg", "front_core_c", "rear_core_c", "speed_kph"],
            "samples": [
                [r[1], r[11], r[6], r[7], r[10]]
                for r in practice(t, car, comp, setup, spec, "winter", (n + 2) % 5)
            ],
        }
    return (
        rid,
        t.gp,
        win,
        team,
        DRIVERS[car],
        t.kind,
        comp,
        sname,
        band(t.temp),
        str(max(spec)),
        title,
        compact(case),
        compact(measured),
    )


COLS = (
    "id,gp,win,team,driver,track_type,compound,session,temperature_band,upgrade_spec,title,body,binding"
)
DEFS = "id TEXT PRIMARY KEY,gp INTEGER,win INTEGER,team TEXT,driver TEXT,track_type TEXT,compound TEXT,session TEXT,temperature_band TEXT,upgrade_spec TEXT,title TEXT,body TEXT,binding TEXT"


def build(path, seed=PUBLIC_SEED):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        scratch = Path(tmp) / "vault"
        conn = sqlite3.connect(scratch)
        conn.execute("PRAGMA page_size=32768")
        with conn:
            conn.execute("CREATE TABLE edition(material TEXT, seed INTEGER)")
            conn.execute("INSERT INTO edition VALUES(?,?)", (S14_MATERIAL, seed))
            for ch, (table, total) in enumerate(TABLES.items()):
                conn.execute(f"CREATE TABLE {table} ({DEFS})")
                per = total // 20
                rows = (
                    record(circuit(gp, seed), ch, n, release_phase(ch, n))
                    for gp in range(1, 21)
                    for n in range(per)
                )
                conn.executemany(f"INSERT INTO {table} VALUES({','.join(['?'] * 13)})", rows)
                conn.execute(f"CREATE INDEX gate_{ch} ON {table}(gp,win)")
        conn.close()
        scratch.chmod(0o444)
        os.replace(scratch, path)


def observation(s, b):
    c = s.cars[b["car"]] if s.cars and "car" in b else None
    t = s.track
    typ = b["type"]
    if typ == "timing":
        j = b["car"]
        block = b["block"]
        if block < 8:
            f = s.focus[j - 8] if j in (8, 9) else ["Medium", "Hard"]
            comp = f[(block // 2) % 2] if block < 7 else "Soft"
            return dict(
                source="Friday timing" if block < 7 else "qualifying",
                compound=comp,
                spec=c["spec"],
                setup=c["setup"],
                samples=practice(
                    t, j, comp, c["setup"], c["spec"], "FP3" if block == 6 else "FP", block
                ),
                qualifying_s=c["quali"] if block == 7 else None,
            )
        start, finish, piece, count = (
            (0, t.w1, block - 8, 2)
            if block < 10
            else (t.w1, t.w2, block - 10, 3)
            if block < 13
            else (t.w2, t.laps, block - 13, 3)
        )
        rows = c["trace"][
            start + piece * (finish - start) // count : start + (piece + 1) * (finish - start) // count
        ]
        return dict(
            source="signed race timing",
            spec=c["spec"],
            setup=c["setup"],
            samples=[sample(r) for r in rows],
            compounds=[r["compound"] for r in rows],
            classification=c["dnf"] or "running" if s.lap < t.laps else c["dnf"] or "finished",
        )
    if typ == "factory":
        i = b["car"] - 8
        result = dict(
            driver=DRIVERS[b["car"]],
            installed=dict(s.selected[i]),
            fitted=s.fitted[i][:],
            account=ledger(s),
            component_wear_pct={p: round(s.pool[i][p][s.selected[i][p] - 1], 3) for p in COMPONENTS},
        )
        if s.clock % 5 == 4:
            pred, real, heat = bench(t, c["spec"])
            result.update(
                tunnel_gain_s=round(pred, 4), track_gain_s=round(real, 4), rear_shift_c=round(heat, 3)
            )
        return result
    if typ == "rival":
        return dict(
            grid_drop=c["grid_drop"] if c else None,
            confirmed_stops=c["stops"][:] if c else [],
            apron=[
                dict(lap=q["at"], notice=q["notice"]) for q in s.signals if q["team"] == b["car"] // 2
            ],
        )
    if typ == "radio":
        if c and c["trace"]:
            r = c["trace"][-1]
            return dict(
                lap=r["lap"],
                tyre=c["comp"],
                rear_core_c=r["rear_core_c"],
                pu_c=r["pu_c"],
                radio=(
                    "Retiring the car: " + c["dnf"]
                    if c["dnf"]
                    else "Rear is breaking away on exit."
                    if r["rear_core_c"] > 105
                    else "Grip is predictable at the moment."
                ),
                last_laps_s=[x["lap_s"] for x in c["trace"][-4:]],
            )
        return dict(qualifying_s=c["quali"] if c else None, comment="Garage checks complete.")
    if typ == "radar":
        return dict(sample_lap=s.lap, reading=t.radar(s.lap))
    return dict(
        budget=round(s.cash, 3),
        minimum_psi=21.5 if t.gp >= 13 else 20.0,
        bracing_above_8=t.gp >= 8,
        classification=s.result if s.clock % 5 == 4 else None,
    )


class Vault:
    def __init__(self, path, seed):
        self.master = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
        if self.master.execute("SELECT * FROM edition").fetchone() != (S14_MATERIAL, seed):
            raise ValueError("Incompatible material.")
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.execute(f"CREATE TABLE desk(channel TEXT,{DEFS})")
        self.db.execute(
            "CREATE VIRTUAL TABLE words USING fts5(title,body,content='desk',content_rowid='rowid')"
        )
        self.db.execute("CREATE INDEX topics ON desk(channel,gp,win)")
        self.released = -1

    def close(self):
        self.db.close()
        self.master.close()

    def release(self, s):
        if self.released == s.clock or s.clock == 100:
            return
        if self.released + 1 != s.clock:
            raise RuntimeError("Skipped a release.")
        gp, win = s.gp, s.clock % 5 + 1
        with self.db:
            for table in TABLES:
                # The composite release predicate applies even while reading the private master.
                rows = self.master.execute(
                    f"SELECT {COLS} FROM {table} WHERE (gp,win)<=(?,?) AND gp=? AND win=? ORDER BY id",
                    (gp, win, gp, win),
                )
                for row in rows:
                    row = list(row)
                    binding = json.loads(row[-1])
                    body = json.loads(row[-2])
                    body.update(
                        origin="synthetic homologation and circuit measurements",
                        circuit=s.track.name,
                        meeting=gp,
                        station=int(row[0].rsplit("-", 1)[1]),
                        channel=table,
                        signed_session=row[7],
                    )
                    actual = observation(s, binding)
                    body["signed_observation"] = actual
                    if binding["type"] == "timing":
                        row[6] = actual.get("compound") or next(
                            iter(actual.get("compounds", [])), row[6]
                        )
                        row[9] = str(max(actual["spec"]))
                    row[-2] = compact(body)
                    row[-1] = ""
                    cur = self.db.execute(
                        "INSERT INTO desk VALUES(" + ",".join(["?"] * 14) + ")", (table, *row)
                    )
                    self.db.execute(
                        "INSERT INTO words(rowid,title,body) VALUES(?,?,?)",
                        (cur.lastrowid, row[10], row[11]),
                    )
        self.released = s.clock

    def query(self, s, table, filters=None, query="", sort_by="newest", page=1):
        channel = enum(table, TABLES)
        filters = obj({} if filters is None else filters, FILTERS)
        page = numeric(page, 1, 100000, True)
        order = enum(sort_by, ("newest", "oldest", "id"))
        where = ["d.channel=?", "(d.gp,d.win)<=(?,?)"]
        args = [channel, s.gp, 5 if s.clock == 100 else s.clock % 5 + 1]
        for k, v in filters.items():
            if v is None or isinstance(v, str) and not v.strip():
                continue
            if k == "gp":
                v = numeric(v, 1, 20, True)
            elif not isinstance(v, (str, int)) or isinstance(v, bool):
                raise Invalid("Filter value must be a label.")
            where.append(f"d.{k}=? COLLATE NOCASE")
            args.append(str(v).strip())
        if not isinstance(query, str):
            raise Invalid("Search text must be a string.")
        terms = re.findall(r"[^\W_]+", query, flags=re.UNICODE)
        if len(terms) > 32 or len(query) > 1024:
            raise Invalid("Use at most 32 search terms.")
        if terms:
            where.append("d.rowid IN (SELECT rowid FROM words WHERE words MATCH ?)")
            args.append(" AND ".join('"' + w + '"' for w in terms))
        joined = " AND ".join(where)
        order_sql = {"newest": "d.gp DESC,d.win DESC,d.id", "oldest": "d.gp,d.win,d.id", "id": "d.id"}[
            order
        ]
        total = self.db.execute("SELECT COUNT(*) FROM desk d WHERE " + joined, args).fetchone()[0]
        rows = self.db.execute(
            "SELECT id AS record_id,title,gp,win,team,driver,compound,session,upgrade_spec FROM desk d WHERE "
            + joined
            + " ORDER BY "
            + order_sql
            + " LIMIT 15 OFFSET ?",
            [*args, 15 * (page - 1)],
        )
        return dict(page=page, total=total, records=[dict(r) for r in rows])

    def read(self, s, rid, offset=0):
        if not isinstance(rid, str):
            raise Invalid("Record unavailable.")
        row = self.db.execute(
            "SELECT id,title,body FROM desk WHERE id=? AND (gp,win)<=(?,?)",
            (rid.strip().upper(), s.gp, 5 if s.clock == 100 else s.clock % 5 + 1),
        ).fetchone()
        if row is None:
            raise Invalid("Record unavailable.")
        n = numeric(offset, 0, 100_000_000, True)
        return dict(
            record_id=row["id"],
            title=row["title"],
            **({"text": row["body"][n:], "offset": n} if n else {"record": json.loads(row["body"])}),
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("path", type=Path)
    p.add_argument("--seed", type=int, default=PUBLIC_SEED)
    a = p.parse_args()
    build(a.path, a.seed)
