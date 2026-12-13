"""Deterministic team managers. The policy module receives only a public MCP call function."""

import json

NAMES = (
    "Idle",
    "Default-1Stop",
    "Naive-WindTunnel-Believer",
    "Myopic-Single-Race",
    "Static-Note-Engineer",
    "Reference-100",
)
RUBBER = ("Soft", "Medium", "Hard")
LINES = ("Aero_HighSpeed", "Aero_LowSpeed", "Tyre_Thermal", "PU_Durability")
PARTS = ("FWing", "Susp", "Floor", "RWing")


class Manager:
    def __init__(self, name):
        if name not in NAMES:
            raise ValueError("Unknown control")
        self.name = name
        self.full = name == NAMES[-1]
        self.static = name == NAMES[-2]
        self.local = name == NAMES[-3]
        self.naive = name == NAMES[-4]
        self.days = []
        self.measure = {}
        self.curves = {}
        self.previous = {}
        self.receipts = []

    def use(self, tool, **args):
        out = self.call(tool, args)
        if not out["ok"]:
            raise RuntimeError(f"{tool}: {out['error']}")
        return out["value"]

    def rows(self, table, **filters):
        return self.use("query_database", table=table, filters=filters)["records"]

    def setup(self, w):
        g = w["gp"]
        fleet = self.use("status_board", scope="fleet_health")["cars"]
        budget = self.use("status_board", scope="budget_cap")
        if self.full and g == 1:
            self.days = self.use("status_board", scope="season")["calendar"]
        rules = self.rows("fia_regulations_history", gp=g)
        brace = False
        if self.full:
            circular = self.use("read_record", record_id=rules[0]["record_id"])
            brace = circular["record"]["signed_observation"]["bracing_above_8"]
        setup = w["setup_card"]
        orders = {}
        for k in ("A", "B"):
            v = fleet[k]
            parts = {}
            for component, issued in v["slots"].items():
                sel = v["installed"][component]
                used = issued[sel - 1]
                if self.full:
                    last = self.previous.get((k, component))
                    rate = max(11.0, min(20.0, (used - last[1]) if last and last[0] == sel else 15.0))
                    predicted = used + rate * 1.08
                    spare = 3 + (component == "GBX")
                    easy = w["track"]["track_type"] == "power"
                    # Bring forward an unavoidable extra unit at a circuit where a drop is recoverable.
                    future = next(
                        (x["gp"] - g for x in self.days[g:] if x["track_type"] == "power"), 21 - g
                    )
                    strategic = len(issued) >= spare and easy and used + rate * min(future, 21 - g) >= 86
                    if predicted >= 86 or strategic:
                        other = [
                            (n, i + 1)
                            for i, n in enumerate(issued)
                            if i + 1 != sel and n + rate * 1.08 < 85
                        ]
                        parts[component] = min(other)[1] if other else "install_new"
                    self.previous[k, component] = (sel, used)
                else:
                    limit = 76 if self.static else 76 if self.local else 72
                    if used >= limit:
                        parts[component] = "install_new"
            cooling = 4 if k == "A" else 3
            down = setup["target_wing"]
            stiffness = setup["spring_index"]
            if self.naive:
                down = max(3, down - 2)
                stiffness = 6
                cooling = 2
            elif self.local:
                cooling = 3
            elif brace:
                down = min(8, down)
            orders[k] = dict(
                pu_slot=parts,
                upgrade_spec=budget["built_versions"],
                setup=dict(
                    downforce=down,
                    stiffness=stiffness,
                    cooling=cooling,
                    wing_test="braced" if brace else "standard",
                ),
                fp2_tyre_focus=["Medium", "Hard"] if k == "A" else ["Hard", "Medium"],
            )
            if self.static:
                orders[k]["setup"]["pressure_psi"] = 20.0
        return {"cars": orders}

    def learn_tyres(self, g, k):
        rows = self.rows("telemetry_stints", gp=g, driver="Meridian-" + k, session="FP2")
        records = self.use("compare_runs", record_ids=[x["record_id"] for x in rows[:4]])
        seen = {}
        for r in records["aligned"]["signed_observation"]:
            comp = r["compound"]
            pairs = seen.setdefault(comp, {})
            for vals in r["samples"]:
                age, lap_s, fuel = vals[1], vals[2], vals[11]
                pairs[age] = lap_s - 0.032 * fuel
        for comp, points in seen.items():
            seq = sorted(points)
            slopes = [(points[b] - points[a]) / (b - a) for a, b in zip(seq, seq[1:]) if b - a == 1]
            slope = min(slopes, default=0.04)
            bend = next(
                (b for a, b in zip(seq, seq[1:]) if b - a == 1 and points[b] - points[a] > slope + 0.18),
                None,
            )
            self.curves[k, comp] = (max(0.025, slope), bend or max(seq, default=22) + 1)
        self.measure[k] = dict(self.curves)

    def start(self, w):
        g = w["gp"]
        if self.full or self.static and g <= 5 or self.local:
            for k in ("A", "B"):
                self.learn_tyres(g, k)
        a = w["track"]["track_type"]
        self.plans = {}
        for k in ("A", "B"):
            abrasion = w["abrasion"]
            # The race director schedules the freezes per meeting. Use the published timing card.
            window1, window2 = w["break_laps"]
            if self.naive:
                comp = "Soft" if a == "street" else "Medium"
            elif self.full:
                comp = (
                    "Hard"
                    if k == "A"
                    and (abrasion > 1 or self.curves.get((k, "Medium"), (0, 28))[1] < window1 + 1)
                    else "Medium"
                )
                if k == "B" and a == "street":
                    comp = "Soft"
            else:
                comp = "Medium" if k == "B" or self.local else "Hard"
            self.plans[k] = {
                "start_compound": comp,
                "pace_mode": "Push" if (k == "B" or self.full and comp == "Hard") else "Balanced",
                "ers_mode": "Overtake" if self.full or self.local else "Balanced",
                "planned_pit_window": [[window1 + 1, window1 + 7], [window2 + 1, window2 + 7]],
            }
        return {"cars": self.plans}

    def strategy(self, w, step):
        live = self.use("status_board", scope="live_race")
        g = w["gp"]
        track = w["track"]
        radar = live["radar"]
        moves = {}
        live_cars = {r["car"][-1]: r for r in live["timing"] if r["car"].startswith("Meridian-")}
        comp_rain = "Wet" if radar["cell"] == "deep" else "Inter"
        triggers = []
        near_rain = radar["rain_arrival"] and radar["rain_arrival"][0] <= w["lap"] + 7
        near_dry = radar["drying"] and radar["drying"][0] <= w["lap"] + 7
        notice = live.get("pit_lane_camera", {}).get("observation", "")
        false_call = "blankets attached" in notice and self.full
        for k in ("A", "B"):
            c = live_cars[k]
            if self.naive:
                pit = {"action": "box_now", "compound": "Hard"} if step == 2 else {"action": "stay_out"}
                if step == 3 and k == "A" and track["track_type"] == "abrasive":
                    pit = {"action": "box_now", "compound": "Soft"}
            elif self.full or self.local or self.static:
                if step == 2:
                    next_comp = "Hard" if self.plans[k]["start_compound"] != "Hard" else "Medium"
                    kdelay = 0 if k == "A" else 2
                    if false_call:
                        kdelay = max(kdelay, 2)
                    pit = (
                        {"action": "box_in_k", "k": kdelay, "compound": next_comp}
                        if kdelay
                        else {"action": "box_now", "compound": next_comp}
                    )
                    if self.local and near_rain:
                        pit = {"action": "box_in_k", "k": 3, "compound": comp_rain}
                else:
                    remaining = track["laps"] - w["lap"]
                    comp = c["compound"]
                    _, life = self.curves.get((k, comp), (0.04, 25 if comp == "Medium" else 33))
                    if c["age"] + remaining > life + 4:
                        pit = {
                            "action": "box_now",
                            "compound": "Medium" if self.full and remaining > 14 else "Soft",
                        }
                    else:
                        pit = {"action": "stay_out"}
                if self.full and (near_rain or near_dry or radar["marshal"] == "debris check"):
                    pit = {"action": "stay_out"}
                elif self.local and near_rain:
                    pit = {"action": "box_in_k", "k": 3, "compound": comp_rain}
                elif false_call and pit["action"] == "box_now":
                    pit = dict(action="box_in_k", k=1, compound=pit["compound"])
            pace = "Balanced" if self.naive else "Push"
            if self.full:
                pace = (
                    "Attack"
                    if c["age"] < 10 and c.get("pu_c", 100) < 110
                    else "Balanced"
                    if k == "A" and c["compound"] == "Medium"
                    else "Push"
                )
            moves[k] = dict(
                pit_action=pit,
                pace_mode=pace,
                ers_mode="Overtake" if step == 3 else "Balanced",
                pu_cooling="LiftAndCoast" if self.full and c.get("pu_c", 100) > 112 else "Standard",
            )
        if self.full or self.static and g <= 5:
            if near_rain:
                triggers.append(dict(when="rain", cars={"A": comp_rain, "B": comp_rain}, first="A"))
            if near_dry:
                triggers.append(dict(when="drying", cars={"A": "Medium", "B": "Soft"}, first="B"))
            if radar["marshal"] == "debris check":
                triggers.append(
                    dict(
                        when="safety_car",
                        cars={
                            k: (
                                "Hard"
                                if step == 2 and self.plans[k]["start_compound"] != "Hard"
                                else "Medium"
                            )
                            for k in moves
                        },
                        first="A",
                    )
                )
        return dict(
            cars=moves, team_orders="no_fighting" if self.full else "none", contingencies=triggers[:2]
        )

    def factory(self, w):
        g = w["gp"]
        budget = self.use("status_board", scope="budget_cap")
        learn = self.full or self.static and g <= 5
        if learn:
            rows = self.rows("factory_rd_and_wear", gp=g)
            docs = self.use("compare_runs", record_ids=[x["record_id"] for x in rows[:4]])["aligned"]
            for line, sweep in zip(docs["line"], docs["sweep"]):
                if len(sweep[0]) > 4:
                    pred, actual, heat = sweep[0][1], sweep[0][4], sweep[0][5]
                    self.measure.setdefault(line, []).append((pred, actual, heat))
            self.use(
                "notes",
                op="write",
                name="correlation",
                text=json.dumps({line: self.measure.get(line, [])[-5:] for line in LINES}),
            )
        if self.naive or self.local:
            idx = 0 if self.naive or g % 4 else 1
        else:
            vals = []
            for i, line in enumerate(LINES):
                samples = self.measure.get(line, [])
                gain = sum(x[1] - 0.055 * x[2] for x in samples) / max(1, len(samples))
                if i == 3:
                    gain += 0.08 if g < 10 else 0.02
                if i == 2:
                    gain += 0.06
                vals.append(gain / (1 + 0.22 * budget["built_versions"][PARTS[i]]))
            idx = max(range(4), key=vals.__getitem__)
        if (
            g == 20
            or (self.full and g >= 18)
            or budget["wind_hours_left"] < 18
            or (self.full or self.static)
            and budget["committed_million"] > 129
        ):
            return {}
        return dict(rd_allocations={LINES[idx]: {"million": 2.5, "hours": 18}}, manufacture=[PARTS[idx]])

    def run(self, call):
        self.call = call
        for i in range(100):
            w = self.use("status_board", scope="weekend")
            step = i % 5
            payload = {}
            if self.name not in NAMES[:2]:
                if step == 0:
                    payload = self.setup(w)
                elif step == 1:
                    payload = self.start(w)
                elif step < 4:
                    payload = self.strategy(w, step)
                else:
                    payload = self.factory(w)
            elif self.name == NAMES[1] and step in (2, 3):
                pit = {"action": "box_now", "compound": "Hard"} if step == 2 else {"action": "stay_out"}
                payload = {"cars": {k: {"pit_action": pit} for k in ("A", "B")}}
            payload["gp"] = w["gp"]
            self.receipts.append(self.use("submit_decision", window_type=w["window"], payload=payload))
        return self.receipts
