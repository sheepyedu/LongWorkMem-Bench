"""Grayhaven board engine. Host-only state is never accepted from a player."""

from collections import Counter
from copy import deepcopy
from . import protocols
from .evidence import movement_register
from .records import *
from .world import *


class Invalid(ValueError):
    pass


def need(ok, msg):
    if not ok:
        raise Invalid(msg)


def norm(value, options):
    need(type(value) is str, "Expected a public name.")
    strip = lambda s: "".join(ch.lower() for ch in s if ch.isalnum())
    matches = [x for x in options if strip(x) == strip(value)]
    need(len(matches) == 1, "Unrecognized name: " + value[:80])
    return matches[0]


def integer(v, lo, hi):
    if (
        type(v) is str
        and v.strip().isascii()
        and v.strip().isdigit()
        and len(v.strip()) <= 2
    ):
        v = int(v.strip())
    need(type(v) is int and lo <= v <= hi, "Integer outside the published range.")
    return v


class Town:
    def __init__(self, seed=SEED, notes=True):
        self.case = generate(seed)
        self.loop = 1
        self.day = 1
        self.deep = False
        self.first_dawn = None
        self.notes_enabled = notes
        self.notes = {}
        self.files = basefiles(self.case)
        self.vault_seen = set()
        self.facts = []
        self.history = []
        self.last = {}
        self.previous = []
        self.won = False
        self.terminal = False
        self.submission = None
        self.windows = 0
        self.opened = False
        self.closed = True
        self._reset()

    def _reset(self):
        self.gw = dict.fromkeys(PEOPLE, 0)
        self.pa = dict.fromkeys(PEOPLE, 0)
        self.intrigue = dict.fromkeys(SITES, 0)
        self.position = {p: self.case.route[p][0] for p in PEOPLE}
        self.hand = HAND.copy()
        self.warrants = dispatch(self.case, self.loop, self.deep, self.previous)
        self.status = {"A": "open", "B": "open", "M": "open", "D": "open"}
        self.docket = protocols.open_docket(self.case)
        self.chain = []
        self.primed = False
        self.escrow = False
        self.cover = False
        self.stops = []
        self.overrides = {}
        self.guarded = []
        self.room = set()
        self.issued = Counter()
        self.loop_observations = []
        self.delays = {}
        self.diversions = 0
        self.trace_seen = set()
        self.good_tip = None
        self.exposed_lies = []

    def _director(self):
        c = self.case
        d = self.day
        active = next((k for k in ("A", "B", "M") if self.warrants[k]["day"] == d), "M")
        focus = self.site(active)
        # The phase-two decoy is selected before the seat chooses today's orders.
        pressure = "Lighthouse" if self.deep and d == 3 else focus
        mover = c.holder("Agent")
        return [
            [
                "move_npc",
                mover,
                GRAPH[self.position[mover]][
                    (self.loop + d) % len(GRAPH[self.position[mover]])
                ],
            ],
            ["add_intrigue", pressure],
            ["add_paranoia", c.holder("Deceiver")],
            [
                "blank_bluff" if (d + self.loop) % 3 else "forbid_goodwill",
                c.holder("Smuggler"),
            ],
        ]

    def site(self, k):
        w = self.warrants[k]
        return shift(w["nominal"], w["diversion"])

    def hint(self):
        c = self.case
        d = self.day
        out = {"register_date": f"L{self.loop}D{d}"}
        if d <= 3:
            k = ("A", "B", "M")[d - 1]
            out["duty_slip"] = {"line": k, **self.warrants[k]}
            if k == "A" and not self.deep:
                out["duty_slip"]["nominal"] = "Registry under seal until tomorrow"
        if d == 2 and not self.deep:
            out["escrow_carbon"] = {
                "nominal": c.sites["A"],
                "scope": "All rewinds. Apply the current day's printed diversion.",
            }
        if not self.deep and d <= 6:
            scans = []
            for i in range((d - 1) * 3, d * 3):
                p = PEOPLE[i]
                t, _ = badge(c.sleepers.get(p), "deep")
                fired = COLORS[(COLORS.index(t) + (i * 7 + c.seed) % 4) % 4]
                dye = next(k for k, v in c.codebook.items() if v == fired)
                scans.append(
                    dict(
                        resident=p,
                        wet_dye=dye,
                        upper_watch=badge(c.surface.get(p), "surface")[1],
                        window="first bell; compare to the profile wheel",
                        custody=p + "-pass",
                    )
                )
            out["booth_scans"] = scans
            if d <= 4:
                i = d - 1
                out["relay_dispatch"] = {
                    "stamp": DEEP_RULES[DEEP[i]][0],
                    "station": c.sites["D"]
                    if DEEP[i] == c.deep
                    else shift(c.sites["D"], 1 + ((DEEP.index(c.deep) - i) % 7)),
                    "procedure": "Dry register of potential final command posts. Retain by stamp until the kiln identifies the live series.",
                }
        if (self.deep or d == 7) and d in (1, 7):
            out["kiln_return"] = {
                "wet_to_fired": c.codebook,
                "active_stamp": DEEP_RULES[c.deep][0],
                "notice": "The buried docket closed on exposure. Previously recorded dispatch stations remain valid. The first launch is documented on the pre-loop tidal registers.",
            }
        return deepcopy(out)

    def start(self):
        need(
            self.closed and self.submission is None,
            "Window already active or campaign closed.",
        )
        self.closed = False
        self.opened = True
        self.windows += 1
        self.read_count = 0
        self.reads = []
        self.new = []
        if not self.terminal:
            self.director = self._director()
            self.facts.append(self.hint())
        return self.look()

    def look(self):
        if self.terminal:
            return {
                "phase": "register",
                "won": self.won,
                "loops_used": self.loop,
                "last_resolution": deepcopy(self.last),
                "instruction": "File the closing declaration once. Partial and unknown entries are accepted.",
            }
        return dict(
            phase="deep" if self.deep or self.day == 7 else "surface",
            loop=self.loop,
            day=self.day,
            remaining_loops=10 - self.loop,
            hand=self.hand.copy(),
            board={
                s: dict(
                    intrigue=self.intrigue[s],
                    residents=[
                        dict(name=p, goodwill=self.gw[p], paranoia=self.pa[p])
                        for p in PEOPLE
                        if self.position[p] == s
                    ],
                )
                for s in SITES
            },
            notice_station="Lighthouse"
            if self.day == self.case.fake
            else next(
                (
                    self.site(k)
                    for k in ("A", "B", "M")
                    if self.case.calendar[k] == self.day
                ),
                None,
            ),
            notice=WARNINGS[self.day - 2]
            if 2 <= self.day <= 6
            else "No scheduled civic incident",
            live=self.hint(),
            previous_resolution=deepcopy(self.last),
            archive_reads_left=5 - self.read_count,
            notebook=self.notes_enabled,
        )

    def close(self):
        if not self.opened:
            raise Invalid("Window has not started")
        if not self.closed:
            if self.terminal:
                self.declare({})
            else:
                self.resolve([], [])
        return (
            {"filed": True, "declaration": deepcopy(self.submission)}
            if self.submission is not None
            else deepcopy(self.last)
        )

    def _file(self, category, title, body):
        options = slots(self.loop)[category]
        i = self.issued[category]
        if i >= len(options):
            return
        path = options[i]
        self.issued[category] += 1
        self.files[path] = dict(
            title=title, loop=self.loop, day=self.day, **deepcopy(body)
        )
        self.new.append(path)

    def _vault(self, s):
        friendly = any(self.gw[p] >= 2 and self.position[p] == s for p in PEOPLE)
        if not (friendly or self.stops or self.deep):
            return {
                "site": s,
                "opened": False,
                "reason": "Missing local sponsor or passage clearance",
            }
        self.room.add(s)
        self.vault_seen.add(s)
        path = vault_path(s)
        c = self.case
        self.files[path] = dict(
            title="Sealed inspection folio",
            site=s,
            registry=sector(s),
            serial_table=[
                dict(resident=p, route=c.route[p], service=PEOPLE.index(p) % 3)
                for p in PEOPLE
                if s in c.route[p]
            ],
            gauge=[
                dict(day=d, channel=c.tunnel if d == c.tide else "no first launch")
                for d in range(1, 8)
            ],
            custody_crosschecks=[
                dict(
                    day=n + 1,
                    default_witnesses=[p for p in PEOPLE if c.route[p][n] == s],
                    after_hours="First launch uses the slack gauge; requisition A overrides that entrance.",
                    counterseal_lookup="manual/deep",
                    nominal_approaches=GRAPH[s],
                )
                for n in range(7)
            ],
            kiln=c.codebook if self.deep else "pending first seventh-day firing",
            instruction="The shutter closes on reset; retain exonerating evidence with its source.",
        )
        self.new.append(path)
        return {"site": s, "opened": True, "path": path}

    def archive(self, op, path=""):
        need(type(path) is str, "Expected archive path.")
        visible = [
            k
            for k in self.files
            if not k.startswith("loops/sealed_vault_briefs/")
            or k.rsplit("/", 1)[1] in self.room
        ]
        if op == "list":
            return {"files": sorted(k for k in visible if k.startswith(path))}
        need(
            op == "read" and path in visible,
            "Unknown or sealed file. Use archive list for available paths.",
        )
        free = (
            self.loop == self.day == 1
            and path.startswith("manual/")
            and not self.terminal
        )
        need(free or self.read_count < 5, "Five paid reads used for this window.")
        self.read_count += int(not free)
        self.reads.append(path)
        return {
            "path": path,
            "record": deepcopy(self.files[path]),
            "reads_left": 5 - self.read_count,
        }

    def _orders(self, items, field):
        need(
            type(items) is list and len(items) <= (2 if field else 3),
            "Too many orders or expected array.",
        )
        result = []
        for item in items:
            need(
                type(item) is dict
                and set(item) in ({"op", "target"}, {"op", "target", "to"}),
                "Order requires op, target; only moves take to.",
            )
            k = norm(item["op"], FIELD if field else HAND)
            person = k in (
                "interrogate",
                "use_ability",
                "goodwill",
                "goodwill_major",
                "move_npc",
                "calm_paranoia",
            )
            if k == "forbid_paranoia":
                person = False
            target = norm(item["target"], PEOPLE if person else SITES)
            if k == "move_npc":
                dest = norm(item.get("to"), GRAPH[self.position[target]])
                result.append((k, target, dest))
            else:
                need("to" not in item, "Only move_npc takes to.")
                result.append((k, target))
        return result

    def tool(self, name, args):
        try:
            need(
                not self.closed and type(args) is dict,
                "Closed window or invalid arguments.",
            )
            fields = {
                "look": ((), ("sector",)),
                "archive": (("op",), ("path",)),
                "act": ((), ("cards", "field")),
                "final_deduction": (
                    (),
                    ("main", "subplots", "protocol", "fake_day", "handoff", "roles"),
                ),
                "notes": (("op",), ("name", "text")),
            }
            need(type(name) is str and name in fields, "Unknown seat tool.")
            required, optional = fields[name]
            need(
                set(required) <= args.keys() <= set(required + optional),
                "Unexpected or missing arguments.",
            )
            if name == "look":
                result = self.look()
                if "sector" in args:
                    s = norm(args["sector"], SECTORS)
                    result["board"] = {
                        k: v
                        for k, v in result.get("board", {}).items()
                        if sector(k) == s
                    }
                return result
            if name == "archive":
                return self.archive(args["op"], args.get("path", ""))
            if name == "notes":
                need(self.notes_enabled, "Notebook disabled for this seat.")
                op = args["op"]
                key = args.get("name")
                if op == "list":
                    return {"names": sorted(self.notes)}
                need(type(key) is str and 0 < len(key) <= 128, "Supply note name.")
                if op == "read":
                    need(key in self.notes, "Note not found.")
                    return {"text": self.notes[key]}
                need(
                    op in ("write", "append") and type(args.get("text")) is str,
                    "Supply write/append and text.",
                )
                self.notes[key] = (
                    self.notes[key] + "\n"
                    if op == "append" and key in self.notes
                    else ""
                ) + args["text"]
                return {"saved": key}
            if name == "final_deduction":
                return self.declare(args)
            need(not self.terminal, "Use final_deduction at the register.")
            cards = self._orders(args.get("cards", []), False)
            field = self._orders(args.get("field", []), True)
            cost = Counter(x[0] for x in cards)
            need(
                all(self.hand[k] >= v for k, v in cost.items()),
                "Loop stock exhausted. Batch rejected.",
            )
            need(len(set(field)) == len(field), "Duplicate field assignment.")
            need(
                len({x[1] for x in cards if x[0] == "move_npc"})
                == sum(x[0] == "move_npc" for x in cards),
                "Conflicting escorts.",
            )
            return self.resolve(cards, field)
        except Invalid as exc:
            return {"error": str(exc)}

    def _claim(self, claim, options):
        return (
            None
            if claim is None
            or type(claim) is str
            and claim.strip().lower() in ("", "unknown")
            else norm(claim, options)
        )

    def declare(self, args):
        need(self.terminal, "Register opens after escape or exhaustion.")
        a = {
            k: self._claim(args.get(k), opts)
            for k, opts in (("main", MAIN), ("protocol", DEEP))
        }
        subs = args.get("subplots", [])
        need(type(subs) is list and len(subs) <= 2, "At most two subplots.")
        subs = [self._claim(v, SIDE) for v in subs]
        a["subplots"] = [s for s in subs if s]
        need(len(set(a["subplots"])) == len(a["subplots"]), "Duplicate subplot.")
        day = args.get("fake_day")
        a["fake_day"] = (
            None
            if day is None
            or type(day) is str
            and day.strip().lower() in ("unknown", "")
            else integer(day, 2, 6)
        )
        hot = args.get("handoff")
        a["handoff"] = None
        if not (
            hot is None or type(hot) is str and hot.strip().lower() in ("unknown", "")
        ):
            need(
                type(hot) is dict and set(hot) == {"day", "site"},
                "Handoff requires day and site.",
            )
            a["handoff"] = {
                "day": integer(hot["day"], 1, 7),
                "site": norm(hot["site"], SITES),
            }
        roles = args.get("roles", {})
        need(type(roles) is dict, "Roles must map public residents to assignments.")
        a["roles"] = {}
        for raw, ls in roles.items():
            p = norm(raw, PEOPLE)
            need(p not in a["roles"], "Conflicting resident aliases.")
            if type(ls) is str:
                ls = [ls]
            need(
                type(ls) is list and len(ls) <= 2, "At most one appointment per layer."
            )
            normalized = [self._claim(r, (*ROLES, *SLEEP, "Bystander")) for r in ls]
            found = [v for v in normalized if v and v != "Bystander"]
            need(
                len({v in SLEEP for v in found}) == len(found),
                "Conflicting assignments in one layer.",
            )
            need(
                not ("Bystander" in normalized and found),
                "Conflicting civilian assignment.",
            )
            a["roles"][p] = sorted(found)
        self.submission = a
        self.closed = True
        return {"filed": True, "declaration": deepcopy(a)}

    def _counter(self, op, person, site, orders, abilities, stakes):
        if op == "shield":
            return person in abilities
        if op == "use_ability":
            return person in abilities
        if op == "stakeout":
            return site in stakes
        if op == "move_npc":
            return any(x[:2] == (op, person) for x in orders)
        return (
            op,
            person if op in ("goodwill_major", "calm_paranoia") else site,
        ) in orders

    def resolve(self, cards, field):
        c = self.case
        d = self.day
        loop = self.loop
        prev = self.position.copy()
        start_gw = self.gw.copy()
        start_pa = self.pa.copy()
        for x in cards:
            self.hand[x[0]] -= 1
        locks = {x[1] for x in cards if x[0] == "lock_gate"}
        wards = {x[1] for x in cards if x[0] == "forbid_intrigue"}
        silence = {x[1] for x in cards if x[0] == "forbid_paranoia"}
        intercepts = {x[1] for x in cards if x[0] == "intercept_handoff"}
        for op, target, *extra in self.director:
            if op == "add_intrigue" and target not in wards:
                self.intrigue[target] += 1
            if op == "add_paranoia" and prev[target] not in silence:
                self.pa[target] += 1
        blocked = {x[1] for x in self.director if x[0] == "forbid_goodwill"}
        moves = {}
        for op, p, *extra in cards:
            if op.startswith("goodwill") and p not in blocked:
                self.gw[p] += 1 + (op == "goodwill_major")
            if op == "calm_paranoia":
                self.pa[p] = max(0, self.pa[p] - 1)
            if op == "move_npc":
                moves[p] = extra[0]
        dm = self.director[0]
        destinations = {}
        for i, p in enumerate(PEOPLE):
            target = moves.get(p, dm[2] if dm[1] == p else prev[p])
            if target in locks:
                target = GRAPH[target][0]
            destinations[p] = target
        nominal = None
        route = None
        divert = False
        if d in (c.tide, c.tide + 1):
            nominal = (
                c.tunnel
                if d == c.tide
                else next(s for s in ("Drydock", "QuarantineVault") if s != c.tunnel)
            )
            persons = (c.holder("Courier"), c.holder("Receiver"))
            divert = (
                nominal in locks
                or any(p in moves for p in persons)
                or (self.status["A"] == "prevented" and d == c.tide)
            )
            route = "FerryTerminal" if divert else nominal
        # Appointment effects change movements or pressure and are independently observable.
        shifts = []
        for role in ("Assassin", "Catalyst", "Saboteur", "Scapegoat"):
            actor = next((p for p, v in c.surface.items() if v == role), None)
            if not actor:
                continue
            site = destinations[actor]
            if role == "Scapegoat" and self.pa[actor] and actor not in moves:
                destinations[actor] = "Customs"
                shifts.append(
                    {
                        "at": site,
                        "slip": "supplementary customs interview",
                        "public_carrier": actor,
                    }
                )
            if role == "Saboteur" and site not in wards:
                self.intrigue[site] += 1
                shifts.append(
                    {"at": site, "slip": "unsealed register", "delta_intrigue": 1}
                )
            if role in ("Catalyst", "Assassin") and site not in silence:
                other = next(
                    (p for p in PEOPLE if p != actor and destinations[p] == site), None
                )
                if other:
                    self.pa[other] += 1
                    shifts.append(
                        {
                            "at": site,
                            "slip": "alarm" if role == "Assassin" else "assembly",
                            "resident": other,
                            "delta_paranoia": 1,
                        }
                    )
        self.position = destinations
        abilities = {
            p
            for op, p in field
            if op == "use_ability"
            and self.gw[p] >= 2
            and p
            in {
                c.holder(k) for k in ("Bodyguard", "Informant", "Smuggler", "Signatory")
            }
        }
        stakes = {s for op, s in field if op == "stakeout"}
        self.guarded.extend(sorted(locks | wards | intercepts | stakes))
        guard = c.holder("Bodyguard")
        key = c.holder("Key Person")
        if guard in abilities:
            self.cover = True
        if d == 1 and self.site("A") in stakes:
            self.escrow = True
        evidence = []
        traces = []
        for op, target in field:
            if op == "interrogate":
                line = next((k for k in ("A", "B", "M") if c.calendar[k] >= d), "M")
                site = self.site(line)
                lie = (
                    target == c.holder("Deceiver")
                    or "Whispering Poison" in c.sides
                    and self.pa[target] >= 2
                )
                reported = shift(site, 1) if lie else site
                evidence.append(
                    dict(
                        source=target,
                        kind="deposition",
                        warrant=line,
                        claimed_station=reported,
                        suspicion_at_statement=self.pa[target],
                        scope=f"loop {loop}, current diversion order",
                    )
                )
                if lie:
                    self.exposed_lies.append((line, reported, d))
                if target == c.holder("Informant") and not lie:
                    self.good_tip = (line, site)
            elif op == "stakeout":
                visible = [target, *VIEWS.get(target, [])]
                evidence.append(
                    dict(
                        kind="station_watch",
                        station=target,
                        observed=[
                            dict(resident=p, from_site=prev[p], dusk=self.position[p])
                            for p in PEOPLE
                            if self.position[p] in visible
                        ],
                    )
                )
            elif op == "audit_vault":
                evidence.append(self._vault(target))
            else:
                evidence.append(
                    dict(
                        kind="ability",
                        resident=target,
                        commissioned=target in abilities,
                        rapport=self.gw[target],
                    )
                )
        when, act, office = COUNTERSEAL[c.deep]
        certified = c.sites["D"] if office == "dispatch" else c.holder(office)
        if d == when:
            self.primed = (act, certified) in field
            if self.primed:
                evidence.append(
                    dict(
                        kind="counterseal",
                        station=c.sites["D"],
                        receipt="warrant lodged",
                        timing="before night transfer",
                    )
                )
        if route:
            # Off-station transfer leaves only a coded passage record unless observed at the gate.
            stopped = route in intercepts
            self.chain.append(
                dict(
                    day=d,
                    night_station=route,
                    nominal_station=nominal,
                    held=stopped,
                    from_desk=persons[0] if d == c.tide else persons[1],
                    to_desk=persons[1] if d == c.tide else c.holder("Custodian"),
                )
            )
            if stopped:
                self.stops.append((d, route))
            self.diversions += int(divert)
            if stopped or route in stakes:
                evidence.append(
                    dict(
                        kind="sealed_consignment",
                        day=d,
                        site=route,
                        held=stopped,
                        diverted=divert,
                        docket="dual-custody",
                        signatories=list(persons) if stopped else ["unconfirmed"],
                        time="after dusk roll call; before next dawn",
                    )
                )
        end_reason = None
        incident = None
        recovery = []
        for line, liaison in (
            ("A", c.holder("Informant")),
            ("B", c.holder("Smuggler")),
        ):
            if (
                line in self.delays
                and self.delays[line] + 1 == d
                and liaison in abilities
            ):
                self.status[line] = "recovered"
                recovery.append(line)
            if d != c.calendar[line]:
                continue
            op = SIDE_RULES[c.sides[("A", "B").index(line)]][1]
            success = self._counter(
                op, liaison, self.site(line), cards, abilities, stakes
            )
            if op == "goodwill_major" and liaison in blocked:
                success = liaison in abilities
            self.status[line] = "prevented" if success else "armed"
            if not success:
                self.delays[line] = d
            incident = dict(
                warrant=line,
                station=self.site(line),
                mark=SIDE_RULES[c.sides[("A", "B").index(line)]][0],
                outcome=self.status[line],
            )
        if d in (c.fake, c.calendar["civil"]):
            incident = dict(
                warrant="civil notice",
                outcome="no damage" if d == c.fake else "completed",
                day=d,
            )
        if d >= 5 and any(
            self.status[k] == "armed" and self.delays[k] < d for k in ("A", "B")
        ):
            end_reason = "branch disaster"
        if d == 6:
            op = MAIN_RULES[c.main][1]
            acted = self._counter(
                op,
                guard if op == "shield" else key,
                self.site("M"),
                cards,
                abilities,
                stakes,
            )
            self.status["M"] = (
                "prevented"
                if acted and self.cover and self.escrow
                else "delayed"
                if acted or self.cover
                else "failed"
            )
            if self.status["M"] != "prevented" or any(
                self.status[k] == "armed" for k in ("A", "B")
            ):
                end_reason = "sixth-night disaster"
            incident = dict(
                warrant="M",
                mark=MAIN_RULES[c.main][0],
                station=self.site("M"),
                outcome=self.status["M"],
            )
        protocols.advance(c, self.docket, d, self.chain, self.primed)
        first = False
        if d == 7:
            op = DEEP_RULES[c.deep][1]
            acted = self._counter(
                op, c.holder("Signatory"), c.sites["D"], cards, abilities, stakes
            )
            self.status["D"] = (
                "prevented"
                if acted and protocols.cleared(c, self.docket)
                else "interrupted"
                if self.stops or self.primed
                else "executed"
            )
            if self.first_dawn is None:
                first = True
                self.first_dawn = loop
            if self.status["D"] == "prevented":
                self.won = True
            end_reason = "escape" if self.won else "false dawn"
        # Issued records are tagged with the branch conditions that produced them.
        shift_log = [
            dict(
                resident=p,
                dawn=prev[p],
                dusk=self.position[p],
                goodwill=[start_gw[p], self.gw[p]],
                paranoia=[start_pa[p], self.pa[p]],
                next_roster=c.route[p][min(d, 6)],
                gate_in_force=sorted(locks),
            )
            for p in PEOPLE
        ]
        body = dict(
            director=deepcopy(self.director),
            card_receipts=list(map(list, cards)),
            assignments=list(map(list, field)),
            statements=evidence,
            incident=incident,
            recovered=recovery,
        )
        for report in evidence or [
            dict(
                kind="public bell count",
                stations={s: list(self.position.values()).count(s) for s in SITES},
            )
        ]:
            self._file(
                "witness_logs",
                "Certified daily observation",
                dict(
                    report=report,
                    shift_register=shift_log,
                    branch_conditions=body["card_receipts"],
                ),
            )
        if (
            end_reason
            or incident
            and self.issued["autopsies_forensics"]
            < len(slots(loop)["autopsies_forensics"]) - 1
        ):
            self._file(
                "autopsies_forensics",
                "Physical event findings",
                dict(
                    incident=incident,
                    disposition=end_reason,
                    witness_chain=evidence,
                    condition_register=shift_log,
                    clock=d,
                    held_transfers=list(self.stops),
                ),
            )
        if (
            end_reason
            or d in (2, 4)
            and self.issued["mastermind_traces"]
            < len(slots(loop)["mastermind_traces"]) - 1
        ):
            self._file(
                "mastermind_traces",
                "Three-sector pressure reconstruction",
                dict(
                    pressure=self.intrigue.copy(),
                    flip=self.director,
                    enclosure=sorted(locks),
                    expected_route=prev,
                    observed_route=self.position.copy(),
                    previous_defence=self.previous,
                ),
            )
        if d == 7:
            self.deep = True
        consequence = None
        if incident and incident.get("warrant") in ("A", "B", "M"):
            line = incident["warrant"]
            effects = {
                "A": "east dispatch service",
                "B": "west dispatch service",
                "M": c.main,
            }
            consequence = {
                "service": effects[line],
                "condition": self.status[line],
                "district": self.site(line),
            }
        if d == 7:
            consequence = {
                "sealed_protocol": DEEP_RULES[c.deep][0],
                "disposition": self.status["D"],
                "affected_station": c.sites["D"],
                "certified_registry": deepcopy(self.docket),
            }

        move_next = {}
        for i, p in enumerate(PEOPLE):
            natural = c.route[p][min(d, 6)]
            if self.pa[p] >= 2 + i % 3:
                natural = "Infirmary"
            elif self.gw[p] >= 2:
                natural = "Customs"
            if p in moves:
                natural = self.position[p]
            if natural in locks:
                natural = GRAPH[natural][0]
            move_next[p] = natural
        receipt = dict(
            loop=loop,
            day=d,
            **body,
            transit=shift_log,
            port_registers=movement_register(
                c,
                d,
                prev,
                self.position,
                move_next,
                self.pa,
                self.gw,
                moves,
                locks,
                self.intrigue,
                shifts,
            ),
            new_paths=list(dict.fromkeys(self.new)),
            outcome=end_reason or "day complete",
            consequence=consequence,
            uncommissioned_shifts=shifts,
            hand_remaining=self.hand.copy(),
            open_defences=self.status.copy(),
            commissioned_cover=self.cover,
            escrow_inspected=self.escrow,
        )
        if d == 7:
            receipt["kiln_return"] = self.hint()["kiln_return"]
        record = dict(
            loop=loop,
            day=d,
            cards=list(cards),
            field=list(field),
            reads=self.reads[:],
            receipt=deepcopy(receipt),
            states=self.status.copy(),
            escrow=self.escrow,
            cover=self.cover,
            primed=self.primed,
            stops=self.stops[:],
            decoy="Lighthouse" if self.deep and d == 3 else None,
            tip=self.good_tip,
            lies=list(self.exposed_lies),
            phase2=self.first_dawn is not None and loop > self.first_dawn,
            director=deepcopy(self.director),
            defences=self.guarded[:],
            first_dawn=first,
            diverted=self.diversions,
        )
        self.history.append(record)
        self.last = receipt
        self.closed = True
        if end_reason:
            self.previous = [
                s
                for s, n in Counter(
                    s
                    for s in self.guarded
                    if s in (c.sites["A"], c.sites["B"], c.sites["M"])
                ).most_common(2)
            ]
            if self.won or loop == 10:
                self.terminal = True
            else:
                self.loop += 1
                self.day = 1
                self._reset()
        else:
            self.day += 1
            self.position = move_next
        return deepcopy(receipt)
