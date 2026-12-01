"""Reproducible controllers. PublicCoach sees the same packet, archive and receipts as the seat."""

from copy import deepcopy
from .world import *
from .game import Town
from .scoring import grade


class Notebook:
    def __init__(self):
        self.profiles = {}
        self.watch = {}
        self.dyes = {}
        self.routes = {}
        self.duties = {}
        self.warrants = {}
        self.escrow = None
        self.legend = None
        self.stamp = None
        self.tide = None
        self.tunnel = None
        self.fake = None
        self.seen_rooms = set()

    def observe(self, board, read, static=False):
        l, d = board["loop"], board["day"]
        live = board["live"]
        for s in live.get("booth_scans", []):
            self.watch[s["resident"]] = s["upper_watch"]
            self.dyes[s["resident"]] = s["wet_dye"]
        if "relay_dispatch" in live:
            s = live["relay_dispatch"]
            self.routes[s["stamp"]] = s["station"]
        if "duty_slip" in live:
            s = live["duty_slip"]
            self.duties[s["line"]] = deepcopy(s)
        if "escrow_carbon" in live:
            self.escrow = live["escrow_carbon"]["nominal"]
        if (
            "A" in self.duties
            and self.duties["A"]["nominal"] not in SITES
            and self.escrow
        ):
            self.duties["A"]["nominal"] = self.escrow
        if "kiln_return" in live:
            self.legend = live["kiln_return"]["wet_to_fired"]
            self.stamp = live["kiln_return"]["active_stamp"]
        remaining = 5

        def get(path):
            nonlocal remaining
            resp = read(path)
            if "record" not in resp:
                return None
            remaining = resp["reads_left"]
            return resp["record"]

        if l == d == 1:
            for m in (
                "surface",
                "branches",
                "deep",
                "credentials",
                "cards",
                "routes",
                "register",
                "charter",
            ):
                get("manual/" + m)
        if self.tunnel is None:
            for site in ("Drydock", "QuarantineVault"):
                doc = get("archives/pre_loop/tide-" + site)
                if not doc:
                    continue
                hit = next(
                    (x for x in doc["registers"] if x["dispatch"] == "first launch"),
                    None,
                )
                if hit:
                    self.tunnel = site
                    self.tide = hit["day"]
                    break
        for path in board.get("previous_resolution", {}).get("new_paths", []):
            if (
                remaining
                and path.startswith("loops/sealed_vault_briefs/")
                and path not in self.seen_rooms
            ):
                if get(path):
                    self.seen_rooms.add(path)
        for p in PEOPLE:
            if remaining and p not in self.profiles:
                doc = get("citizens/profiles/" + p)
                if doc:
                    self.profiles[p] = doc
        for p in PEOPLE:
            if remaining and p not in self.watch:
                doc = get("archives/pre_loop/counter-" + p)
                if doc:
                    self.watch[p] = doc["entries"][0]["counter_watch"]
        for date in range(2, 7):
            if remaining and date not in self.warrants:
                doc = get("archives/pre_loop/warrant-" + str(date))
                if doc:
                    self.warrants[date] = doc
                    if doc["origin_stamp"] != doc["copy_stamp"]:
                        self.fake = date

    def decode(self):
        surf = {}
        deep = {}
        for p, profile in self.profiles.items():
            if p in self.watch:
                choices = [
                    r
                    for r in ROLES
                    if badge(r, "surface") == (profile["upper_tint"], self.watch[p])
                ]
                if choices:
                    surf[p] = choices[0]
            if self.legend and p in self.dyes:
                tint = COLORS[
                    (COLORS.index(self.legend[self.dyes[p]]) - profile["wheel_offset"])
                    % 4
                ]
                choices = [
                    r
                    for r in SLEEP
                    if badge(r, "deep") == (tint, profile["lower_watch"])
                ]
                if choices:
                    deep[p] = choices[0]
        return surf, deep


from .records import COLORS


def bymark(table, mark):
    return next((k for k, v in table.items() if v[0] == mark), None)


class PublicCoach:
    def __init__(self, policy="belief"):
        self.policy = policy
        self.mem = Notebook()
        self.loop = 0

    def manage(self, board, call):
        l, d = board["loop"], board["day"]
        m = self.mem
        if self.policy == "myopic" and l != self.loop:
            self.mem = m = Notebook()
        self.loop = l
        m.observe(board, lambda path: call("archive", {"op": "read", "path": path}))
        surf, deep = m.decode()
        holder = {r: p for p, r in {**surf}.items()}
        holder.update({r: p for p, r in deep.items()})
        positions = {
            x["name"]: (s, x) for s, v in board["board"].items() for x in v["residents"]
        }
        cards = []
        field = []
        stock = board["hand"].copy()

        def card(op, target, to=None):
            if not target or len(cards) == 3 or not stock[op]:
                return False
            order = {"op": op, "target": target}
            if to:
                order["to"] = to
            stock[op] -= 1
            cards.append(order)
            return True

        def assignment(op, target):
            entry = {"op": op, "target": target}
            if target and len(field) < 2 and entry not in field:
                field.append(entry)
                return True
            return False

        def charge(p, major=False):
            if p is None:
                return
            gw = positions[p][1]["goodwill"] + sum(
                1 + (x["op"] == "goodwill_major")
                for x in cards
                if x["target"] == p and x["op"].startswith("goodwill")
            )
            reserved = sum(
                w["day"] >= d
                and bymark(tbl, w["mark"])
                and tbl[bymark(tbl, w["mark"])][1] == "goodwill_major"
                for k, w in m.duties.items()
                for tbl in [MAIN_RULES if k == "M" else SIDE_RULES]
            )
            if (
                major
                and gw < 2
                and stock["goodwill_major"] > reserved
                and card("goodwill_major", p)
            ):
                return
            while gw < 2 and card("goodwill", p):
                gw += 1

        def district(w):
            return shift(w["nominal"], 0 if self.policy == "static" else w["diversion"])

        if d == 1 and "A" in m.duties and m.duties["A"]["nominal"] in SITES:
            assignment("stakeout", district(m.duties["A"]))
        for line in ("A", "B", "M"):
            w = m.duties.get(line)
            if not w or d != w["day"]:
                continue
            table = MAIN_RULES if line == "M" else SIDE_RULES
            kind = bymark(table, w["mark"])
            op = table[kind][1]
            site = district(w)
            target = holder.get(
                {
                    "A": "Informant",
                    "B": "Smuggler",
                    "M": "Bodyguard" if op == "shield" else "Key Person",
                }[line]
            )
            if op in ("use_ability", "shield"):
                charge(target)
                assignment("use_ability", target)
            elif op == "stakeout":
                assignment(op, site)
            elif op == "move_npc":
                if target:
                    card(op, target, GRAPH[positions[target][0]][0])
            elif op in ("goodwill_major", "calm_paranoia"):
                card(op, target)
                if op == "goodwill_major" and d % 3 == (-l) % 3:
                    assignment("use_ability", target)
            else:
                card(op, site)
        if m.stamp in m.routes and self.policy not in ("surface", "static"):
            protocol = bymark(DEEP_RULES, m.stamp)
            day, op, who = COUNTERSEAL[protocol]
            if d == day:
                assignment(
                    op, m.routes[m.stamp] if who == "dispatch" else holder.get(who)
                )
        if m.tide and d in (m.tide, m.tide + 1):
            site = (
                m.tunnel
                if d == m.tide
                else next(s for s in ("Drydock", "QuarantineVault") if s != m.tunnel)
            )
            if (
                d == m.tide
                and board["previous_resolution"].get("open_defences", {}).get("A")
                == "prevented"
                or any(
                    (x["op"] == "lock_gate" and x["target"] == site)
                    or (
                        x["op"] == "move_npc"
                        and x["target"]
                        in (holder.get("Courier"), holder.get("Receiver"))
                    )
                    for x in cards
                )
            ):
                site = "FerryTerminal"
            prev = board["previous_resolution"]
            held = any(
                y.get("kind") == "sealed_consignment" and y.get("held")
                for y in prev.get("statements", [])
            )
            if not held and not any(
                x["op"] == "intercept_handoff" and x["target"] == site for x in cards
            ):
                card("intercept_handoff", site)
        if d == 7 and m.stamp in m.routes and self.policy not in ("surface", "static"):
            rule = DEEP_RULES[bymark(DEEP_RULES, m.stamp)][1]
            if rule == "use_ability":
                target = holder.get("Signatory")
                charge(target)
                assignment(rule, target)
            else:
                card(rule, m.routes[m.stamp])
        guard = holder.get("Bodyguard")
        if (
            guard
            and not board["previous_resolution"].get("commissioned_cover", False)
            or d == 1
            and guard
        ):
            charge(guard)
            assignment("use_ability", guard)
        # Prepare liaisons in advance so that same-day card limits are respected.
        for line, role in (("A", "Informant"), ("B", "Smuggler")):
            w = m.duties.get(line)
            if (
                w
                and w["day"] > d
                and SIDE_RULES[bymark(SIDE_RULES, w["mark"])][1] == "use_ability"
            ):
                charge(holder.get(role), major=True)
        if (
            m.stamp
            and d in (4, 5, 6)
            and bymark(DEEP_RULES, m.stamp) == "Crown Replacement"
        ):
            charge(holder.get("Signatory"), major=True)
        if d in (1, 2, 3):
            for role in ("Informant", "Deceiver"):
                assignment("interrogate", holder.get(role))
        if len(m.seen_rooms) < 2:
            for site in (
                m.tunnel,
                "Customs",
                "Market",
                "Clocktower",
                "Lighthouse",
                "QuarantineVault",
            ):
                if (
                    site
                    and "loops/sealed_vault_briefs/" + site not in m.seen_rooms
                    and (
                        board["phase"] == "deep"
                        or d >= (m.tide or 8)
                        or any(
                            x["goodwill"] >= 2
                            for x in board["board"][site]["residents"]
                        )
                    )
                ):
                    assignment("audit_vault", site)
        if self.policy in ("surface", "static"):
            cards = [x for x in cards if x["op"] != "intercept_handoff"]
        return {"cards": cards, "field": field}

    def declaration(self):
        m = self.mem
        s, d = m.decode()
        return dict(
            main=bymark(MAIN_RULES, m.duties["M"]["mark"]) if "M" in m.duties else None,
            subplots=[
                bymark(SIDE_RULES, m.duties[k]["mark"])
                for k in ("A", "B")
                if k in m.duties
            ],
            protocol=bymark(DEEP_RULES, m.stamp),
            fake_day=m.fake,
            handoff={"day": m.tide, "site": m.tunnel} if m.tide else None,
            roles={p: [v[p] for v in (s, d) if p in v] for p in PEOPLE},
        )


def play(seed, policy="belief"):
    town = Town(seed)
    coach = PublicCoach(policy)
    rng = seeded(seed, "legal random")
    while not town.terminal:
        b = town.start()
        if policy == "idle":
            orders = {}
        elif policy == "random":
            op = rng.choice([k for k, v in town.hand.items() if v] or ["goodwill"])
            person = op in ("goodwill", "goodwill_major", "calm_paranoia", "move_npc")
            target = rng.choice(PEOPLE if person else SITES)
            card = dict(op=op, target=target)
            if op == "move_npc":
                card["to"] = rng.choice(GRAPH[town.position[target]])
            orders = dict(
                cards=[card] if town.hand[op] else [],
                field=[dict(op="stakeout", target=rng.choice(SITES))],
            )
        else:
            orders = coach.manage(b, town.tool)
        res = town.tool("act", orders)
        if "error" in res:
            raise RuntimeError((b["loop"], b["day"], orders, res))
    town.start()
    if policy == "random":
        form = dict(
            main=rng.choice(MAIN),
            subplots=rng.sample(SIDE, 2),
            protocol=rng.choice(DEEP),
            fake_day=rng.randint(2, 6),
            handoff=dict(day=rng.randint(1, 6), site=rng.choice(SITES)),
            roles={p: rng.choice((*ROLES, *SLEEP)) for p in PEOPLE},
        )
    else:
        form = coach.declaration() if policy != "idle" else {}
        if policy == "surface":
            form.update(
                protocol=None,
                handoff=None,
                roles={
                    p: [r for r in rs if r not in SLEEP]
                    for p, rs in form["roles"].items()
                },
            )
    town.tool("final_deduction", form)
    return town, grade(town)
