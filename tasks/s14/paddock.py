"""Participant-facing handbook, observation panels and six MCP descriptions."""

from tasks.protocol import S14_INTERFACE_LEGACY

from .physics import (
    COMPOUNDS,
    COMPONENTS,
    DRIVERS,
    ERS,
    LINES,
    OWN,
    PACE,
    PARTS,
    PHASES,
    TEAMS,
    TYRE_STOCK,
    calendar_row,
    circuit,
)
from .orders import enum
from .season import rank, standings

TABLES = {
    "telemetry_stints": 6400,
    "factory_rd_and_wear": 1800,
    "rival_intelligence": 2200,
    "radio_and_debriefs": 2200,
    "track_and_weather": 2200,
    "fia_regulations_history": 1400,
}
FILTERS = (
    "gp",
    "team",
    "driver",
    "track_type",
    "compound",
    "session",
    "temperature_band",
    "upgrade_spec",
)
SCOPES = ("season", "weekend", "live_race", "fleet_health", "budget_cap")

BRIEF = """You lead Meridian, a two-car midfield team, through one continuous twenty-meeting season.
Use the six pit wall tools throughout. Win constructors' points, run the cars within the sporting rules,
balance development and component life, and learn from the archives. A qualifies quickly but wears rear
tyres hard. B gives away about 0.15 s in qualifying, preserves rubber and is steadier on wet asphalt.
The other nine teams develop and may learn your pit habits. The calendar and homologation trials are
available locally. Qualifying, race observations, accounts and circulars are released when signed.
Use status_board for the current weekend, timing, fleet ledger, budget or calendar. Search a channel
then read or compare its records. Notes are private, editable and persist through every weekend.
Only send fields for the active window. The receipt identifies any inactive fields skipped by the desk.
At the debrief, review what actually happened before sending work to the factory. Submit all five
windows per meeting, through GP20. Use your own judgment about what to read and record."""

GUIDE = {
    "pre_weekend": "In payload.cars.A and .B, pu_slot maps ICE/MGU/GBX to an owned integer slot or install_new. Only the next unused slot can be issued. Each car has season allowances 3/3/4; opening an extra slot drops ten places once that weekend. upgrade_spec maps FWing/Susp/Floor/RWing to built versions (0 = launch). setup takes downforce/stiffness 1..10, cooling 1..5, pressure_psi 18..25 and wing_test standard/braced. fp2_tyre_focus is a pair of distinct compounds. Split A/B fits are allowed. Omitted slots/specs keep installed hardware; omitted setup is 5/5/3 at current legal minimum.",
    "pre_race": "For cars.A and .B set start_compound Soft/Medium/Hard/Inter/Wet, pace_mode Conserve/Balanced/Push/Attack, ers_mode Harvest/Balanced/Overtake and planned_pit_window as up to two inclusive [first,last] lap pairs. Plans reserve crew readiness only. A stop outside a reserved band costs 0.55 s. Omissions start Medium/Balanced/Balanced with one early crew reservation.",
    "race_inflection": "For cars.A and .B set pit_action: {action:stay_out}, {action:box_now,compound:Hard} or {action:box_in_k,k:1..6,compound:Medium}. Stops occur at lap end: box_now services the end of the next lap, box_in_k waits k further laps. Fresh tyres affect the following lap. pace_mode and ers_mode persist; pu_cooling is Standard or LiftAndCoast. At first break an omitted pit_action calls both for Hard; at the second it stays out. team_orders can be none, swap, no_fighting, or {action:hold_rival,driver:B,laps:1..4}. Swap needs cars close together. contingencies is a list of at most two {when:rain|heavy_rain|drying|safety_car,cars:{A:Inter,B:Inter},first:A|B}. A trigger observes the event during the lap, supersedes that car's pending stop and staggers the second car by one lap. Conditions expire at the next break. A missed or empty rack cannot supply a tyre.",
    "post_race_debrief_rd": "Read signed race stints, the teardown and tunnel/track correlation before closing. rd_allocations maps Aero_HighSpeed/Aero_LowSpeed/Tyre_Thermal/PU_Durability to {million:0..6,hours:0..48} per line. Each version takes cumulative $2.5M AND 18 hours on that line (both resources must accompany each allocation). manufacture lists up to four assemblies FWing/Susp/Floor/RWing respectively. Fabricating a researched version costs $0.35M, two weekends' lead for FWing and one for others. A spare costs $0.15M. Fit delivered versions explicitly. Empty payload with gp only closes without new work.",
}


def schema(name, description, properties, required=()):
    return dict(
        name=name,
        description=description,
        inputSchema=dict(
            type="object", properties=properties, required=list(required), additionalProperties=False
        ),
    )


S = {"type": "string"}


def fields(properties, required=()):
    return {
        "type": "object",
        "properties": {**properties, "comment": S},
        "required": list(required),
        "additionalProperties": False,
    }


def options(values):
    return {"type": "string", "enum": list(values)}


def number(lo, hi, kind="integer"):
    return {"type": kind, "minimum": lo, "maximum": hi}


def array(items, lo, hi):
    return {"type": "array", "items": items, "minItems": lo, "maxItems": hi}


COMPOUND = options(COMPOUNDS)
CAR_FORM = fields(
    {
        "pu_slot": fields({p: {"anyOf": [{"type": "integer", "minimum": 1}, S]} for p in COMPONENTS}),
        "upgrade_spec": fields({p: number(0, 8) for p in PARTS}),
        "setup": fields(
            {
                "downforce": number(1, 10),
                "stiffness": number(1, 10),
                "cooling": number(1, 5),
                "pressure_psi": number(18, 25, "number"),
                "wing_test": options(("standard", "braced")),
            }
        ),
        "fp2_tyre_focus": array(COMPOUND, 2, 2),
        "start_compound": COMPOUND,
        "pace_mode": options(PACE),
        "ers_mode": options(ERS),
        "planned_pit_window": array(array(number(1, 60), 2, 2), 0, 2),
        "pit_action": {
            "anyOf": [
                options(("stay_out",)),
                fields(
                    {
                        "action": options(("stay_out", "box_now", "box_in_k")),
                        "compound": COMPOUND,
                        "k": number(1, 6),
                    },
                    ("action",),
                ),
            ]
        },
        "pu_cooling": options(("Standard", "LiftAndCoast")),
    }
)
TEAM_ACTION = options(("none", "swap", "no_fighting", "hold_rival"))
PAYLOAD = fields(
    {
        "gp": number(1, 20),
        "cars": fields(dict.fromkeys(("A", "B"), CAR_FORM)),
        "rd_allocations": fields(
            {
                k: fields({"million": number(0, 6, "number"), "hours": number(0, 48, "number")})
                for k in LINES
            }
        ),
        "manufacture": array(options(PARTS), 0, 4),
        "team_orders": {
            "anyOf": [
                TEAM_ACTION,
                fields({"action": TEAM_ACTION, "driver": options(("A", "B")), "laps": number(1, 4)}),
            ]
        },
        "contingencies": array(
            fields(
                {
                    "when": options(("rain", "heavy_rain", "drying", "safety_car")),
                    "cars": fields({"A": COMPOUND, "B": COMPOUND}),
                    "first": options(("A", "B")),
                },
                ("when", "cars"),
            ),
            0,
            2,
        ),
    },
    ("gp",),
)
TOOLS = [
    schema(
        "status_board",
        "Current timing, season calendar and standings, team health or factory account. Weekend includes the current order form.",
        {"scope": {"type": "string", "enum": list(SCOPES)}},
    ),
    schema(
        "query_database",
        "Search released engineering records. Literal full-text terms, structured filters, 15 results per page; page numbering starts at 1. Temperature bands cool/warm/hot.",
        {
            "table": {"type": "string", "enum": list(TABLES)},
            "filters": {
                "type": "object",
                "properties": {k: ({"type": "integer"} if k == "gp" else S) for k in FILTERS},
                "additionalProperties": False,
            },
            "query": S,
            "sort_by": {"type": "string", "enum": ["newest", "oldest", "id"]},
            "page": {"type": "integer", "minimum": 1},
        },
        ["table"],
    ),
    schema(
        "read_record",
        "Read a released record in full. Optional offset is a zero-based character offset into its JSON text.",
        {"record_id": S, "offset": {"type": "integer", "minimum": 0}},
        ["record_id"],
    ),
    schema(
        "compare_runs",
        "Align the top-level fields, samples and signed observations of two to four released records without fitting a model.",
        {"record_ids": {"type": "array", "items": S, "minItems": 2, "maxItems": 4}},
        ["record_ids"],
    ),
    schema(
        "submit_decision",
        "Seal one window. Pass its name and payload with current integer gp. For per-car orders use cars:{A:{...},B:{...}}. Call status_board(weekend) for exact fields, defaults and example. An invalid order leaves the window open.",
        {"window_type": {"type": "string", "enum": list(PHASES)}, "payload": PAYLOAD},
        ["window_type", "payload"],
    ),
    schema(
        "notes",
        "Private engineering notebook carried through the season. Write replaces one named note. Names are literal notebook keys.",
        {"op": {"type": "string", "enum": ["list", "read", "write", "delete"]}, "name": S, "text": S},
        ["op"],
    ),
]


def ledger(s):
    return dict(
        committed_million=round(s.cash, 3),
        cap_million=135.0,
        wind_hours_left=round(s.hours, 3),
        research_versions={p: round(n, 3) for p, n in zip(PARTS, s.research)},
        built_versions=dict(zip(PARTS, s.stock)),
        pending=[dict(due_gp=gp, part=PARTS[j], version=v) for gp, j, v in s.jobs],
        cost_per_new_unit_million=0.22,
        series=list(zip(LINES, PARTS)),
    )


def fleet(s):
    out = {}
    for i, k in enumerate(("A", "B")):
        c = s.cars[8 + i] if s.cars else None
        out[k] = dict(
            slots={p: [round(v, 2) for v in vs] for p, vs in s.pool[i].items()},
            installed=dict(s.selected[i]),
            fitted=dict(zip(PARTS, s.fitted[i])),
            race_wear_pct=dict(zip(COMPONENTS, [round(x, 2) for x in c["wear"]])) if c else None,
            tyres_remaining=c["tyres"].copy() if c else TYRE_STOCK.copy(),
            sampling=s.focus[i] if c else None,
            energy_pct=round(c["energy"], 1) if c else None,
        )
    return out


def tower(s):
    if not s.grid:
        return []
    order = rank(s.cars) if s.lap else s.grid
    first = s.cars[order[0]]["elapsed"]
    rows = []
    for n, j in enumerate(order):
        c = s.cars[j]
        r = c["trace"][-1] if c["trace"] else {}
        row = dict(
            position=n + 1,
            car=DRIVERS[j],
            grid=s.grid.index(j) + 1,
            qualifying_s=c["quali"],
            gap_to_leader_s=round(c["elapsed"] - first, 2),
            compound=c["comp"] if s.lap else None,
            age=c["age"],
            last3_s=[x["lap_s"] for x in c["trace"][-3:]],
            retired=c["dnf"],
        )
        if j in OWN and r:
            row.update(
                {
                    k: r[k]
                    for k in (
                        "front_core_c",
                        "rear_core_c",
                        "front_surface_c",
                        "rear_surface_c",
                        "fuel_kg",
                        "pu_c",
                    )
                }
            )
        rows.append(row)
    return rows


def board(s, scope="weekend"):
    scope = enum(scope, SCOPES)
    t = s.track
    out = dict(gp=s.gp, window=s.phase, closed_windows=s.clock, circuit=t.name)
    if scope == "season":
        pts = s.team_points
        out.update(
            calendar=[calendar_row(circuit(n, s.seed)) for n in range(1, 21)],
            constructors=[(TEAMS[i], pts[i]) for i in standings(pts)],
            drivers=[(DRIVERS[i], s.points[i]) for i in standings(s.points)],
        )
    if scope == "budget_cap":
        out.update(ledger(s))
    if scope == "fleet_health":
        out.update(
            cars=fleet(s),
            mechanical_limits="75% loss of power, 88% compulsory retirement or four consecutive laps at 119 C.",
        )
    if scope in ("weekend", "live_race"):
        out.update(
            track=calendar_row(t),
            lap=s.lap,
            break_laps=[t.w1, t.w2],
            radar=t.radar(s.lap),
            abrasion=t.abrasion,
            setup_card=dict(target_wing=t.wings, spring_index=t.spring),
            pit_loss_under_sc_s=round(0.52 * t.pit, 2),
        )
        if s.signals and s.phase in PHASES[2:4]:
            q = s.signals[-1]
            out["pit_lane_camera"] = {"team": TEAMS[q["team"]], "observation": q["notice"]}
        if s.interface != S14_INTERFACE_LEGACY and s.phase in PHASES[2:4]:
            out["available_box_compounds"] = {
                key: [tyre for tyre, amount in s.cars[j]["tyres"].items() if amount > 0]
                for key, j in zip(("A", "B"), OWN)
            }
        if scope == "live_race":
            out.update(timing=tower(s), fleet=fleet(s))
        else:
            out["order_form"] = GUIDE.get(
                "race_inflection" if s.phase in PHASES[2:4] else s.phase, "Season closed."
            )
            if s.interface != S14_INTERFACE_LEGACY and s.phase in PHASES[2:4]:
                out["order_form"] += (
                    " Either box action accepts any tyre in that car's available_box_compounds, "
                    "including Inter or Wet. Hard and Medium above are examples. The rain trigger fires at "
                    "water >= 0.30 mm, heavy_rain at >= 0.80 mm, and drying when water returns to <= 0.22 mm."
                )
            if s.interface != S14_INTERFACE_LEGACY and s.phase == PHASES[4]:
                out["order_form"] += (
                    " Each allocation adds the smaller of million/2.5 and hours/18 to that "
                    "line's accumulated research. Research is credited before manufacture. An order fabricates "
                    "the highest complete version, including work funded now. The receipt identifies its version "
                    "and due meeting. Classification rows pair each car with its race points."
                )
            example = (
                {"cars": {"A": {"setup": {"cooling": 3}}}},
                {"cars": {"A": {"start_compound": "Medium"}}},
                {"cars": {"A": {"pit_action": {"action": "stay_out"}}}},
                {"team_orders": "no_fighting"},
                {
                    "rd_allocations": {"Tyre_Thermal": {"million": 2.5, "hours": 18}},
                    "manufacture": ["Floor"],
                },
            )
            if s.phase != "finished":
                out["example"] = {
                    "window_type": s.phase,
                    "payload": {"gp": s.gp, **example[s.clock % 5]},
                }
        if s.result:
            out["classified"] = s.result
    return out
