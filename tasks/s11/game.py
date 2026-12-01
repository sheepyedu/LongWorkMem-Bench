"""Grayhaven four-docket game. Only public operations can change the live register."""

from collections import Counter
from copy import deepcopy
from .registry import (
    CASES,
    LEAVES,
    FLEETS,
    CIVIC,
    FINAL_DAY,
    MAX_DAYS,
    PRIMARY,
    Ticket,
    calendar,
    circulars,
    clock,
    effective,
    packet,
    petitions,
    sample,
)
from .world import PEOPLE, SITES, SEED, seeded, routes
from .traffic import scene, berth
from .records import BRIEF


class Invalid(ValueError):
    pass


def need(test, why):
    if not test:
        raise Invalid(why)


def token(x):
    if not isinstance(x, (str, int)) or isinstance(x, bool):
        raise Invalid("Expected a public name or code.")
    return "".join(c for c in str(x).casefold() if c.isalnum())


def same(a, b):
    return token(a) == token(b)


def name(x, values):
    for v in values:
        if same(x, v):
            return v
    raise Invalid("Unrecognized public name.")


def countermark(case, m, booked, parcel, landing, board):
    if case == CASES[0]:
        return next(
            x["desk_mark"] for x in board["station_book"] if x["station"] == landing
        )
    if case == CASES[2]:
        return str(parcel["waybill"]["physical_counterfoil"])
    person = (
        parcel["porter"]
        if case == CASES[1]
        else m["deputy"]
        if booked == m["chair"]
        else m["chair"]
    )
    return next(
        x["duty_mark"] for x in board["staff_roster"] if x["resident"] == person
    )


class Town:
    def __init__(self, seed=SEED, notes=False):
        need(notes is False, "Single unassisted seat only.")
        self.seed = seed
        self.books = {c: sample(seed, c) for c in CASES}
        self.notices = circulars(seed, self.books)
        self.jobs = calendar(seed, self.books)
        self.calendar = {j.name: j for j in self.jobs}
        self.petitions = petitions(self.books, self.notices)
        self.routes = routes(seed)
        self.windows = 0
        self.closed = True
        self.terminal = False
        self.submission = None
        self.last = {}
        self.accepted_bookings = {}
        self.receipts = {}
        self.held = set()
        self.copies = {}
        self.failures = []
        self.history = []
        self.files = {"manual/charter": {"path": "manual/charter", "text": BRIEF}}
        self.files["office/title-index"] = {"entries": self.receipts}
        self.release = {}
        self.embarked = {}
        self.bookings = {}
        self.fuel = {}
        self.bonds = 0
        self.reserve_bonds = 0
        self.current_traffic = Counter()
        self.previous_traffic = Counter()
        self.daily = {}
        self.reads = []
        self.read_count = 0
        self.days = 0
        for c in CASES:
            for leaf in LEAVES:
                key = c + "/" + leaf
                self.release[key] = self.calendar[key].day
                self.files[key] = packet(c, leaf, self.books[c])
            for n in self.notices[c]:
                self.release[c + "/" + n["instrument"]] = n["issued"]
                self.files[c + "/" + n["instrument"]] = n

    def active(self):
        if self.days <= FINAL_DAY:
            return [j for j in self.jobs if j.day == self.days]
        # Late arrivals use an actual new hearing on the docket's rotating service day.
        remaining = [c for c in CASES if c + "/arrival" not in self.receipts]
        if not remaining:
            return []
        c = remaining[(self.days - FINAL_DAY - 1) % len(remaining)]
        old = self.calendar[c + "/arrival"]
        return [Ticket(c + "/appeal", c, "appeal", self.days, old.tab, old.earlier)]

    def visible(self, path):
        if path in ("manual/charter", "office/title-index"):
            return True
        if path not in self.release or self.release[path] > self.days:
            return False
        if path.rsplit("/", 1)[1] not in LEAVES:
            return True
        return (
            self.days <= self.release[path] + 1
            or path in self.held
            or self.windows <= self.copies.get(path, 0)
        )

    def start(self):
        need(self.closed and self.submission is None, "Cannot open another window.")
        self.windows += 1
        self.closed = False
        self.reads = []
        self.read_count = 0
        if self.terminal:
            return deepcopy(self.look())
        self.days, self.loop, self.day, self.phase = clock(self.windows)
        if self.phase == "morning":
            self.embarked = {}
            self.bookings = {}
            if self.day == 1:
                self.previous_traffic, self.current_traffic = (
                    self.current_traffic,
                    Counter(),
                )
                self.fuel = {b: 6 for pair in FLEETS.values() for b in pair}
                self.bonds = 2
        self.daily = scene(
            self.seed,
            self.books,
            self.routes,
            self.days,
            self.phase,
            self.previous_traffic,
            self.bookings,
        )
        return deepcopy(self.look())

    def card(self, j):
        i = CASES.index(j.case)
        b = self.books[j.case]
        p = b["prints"][j.tab]
        primary = PEOPLE[(j.day + i) % 18]
        alternate = PEOPLE[(j.day + i + 3) % 18]
        return dict(
            chair=primary,
            deputy=alternate,
            fleet=list(FLEETS)[(j.day + i) % 3],
            press=p["press"],
            cut=p["cut"],
            lane=p["lane"],
            home_berth=SITES[(j.day + i) % 9],
            warrant="COLLECTION-" + str(j.day),
            endorsement="COUNTER-" + j.case,
        )

    def look(self):
        if self.terminal:
            return dict(
                phase="register",
                petitions=self.petitions,
                physical_register=self.receipts,
                missed=[x for x in self.failures[-10:]],
                instruction="File the four petitions. You may inspect still-open records before filing.",
            )
        jobs = []
        for j in self.active():
            info = j.public(self.books[j.case]["aliases"])
            if j.stage in (*LEAVES, "bond"):
                info["collection_card"] = self.card(j)
            jobs.append(info)
        day = self.days
        leaves = [
            {"path": k, "record": self.files[k]}
            for k, v in self.release.items()
            if v == day and self.phase == "morning"
        ]
        return dict(
            loop=self.loop,
            day=self.day,
            service_day=day,
            phase=self.phase,
            jobs=jobs,
            open_orders=leaves,
            petitions_received={
                c: v for i, (c, v) in enumerate(self.petitions.items()) if day >= 18 + i
            },
            maritime_register=self.daily,
            bookings=self.bookings,
            ship_classes=FLEETS,
            sailings=self.fuel,
            indemnities=self.bonds + self.reserve_bonds,
            clocktower_register={
                k: v for k, v in self.receipts.items() if v["day"] >= day - 1
            },
            upcoming=[
                j.public(self.books[j.case]["aliases"])
                for j in self.jobs
                if day < j.day <= day + 3
            ],
            previous_resolution=self.last,
            appeal_right=day > FINAL_DAY,
            archive_rule="Read up to five issued documents. Morning recall opens a closed folio that evening. See manual/charter for the docket-specific countermarks.",
        )

    def archive(self, args):
        op = args.get("op")
        need(op in ("read", "list"), "Use archive list or read.")
        if op == "list":
            need(
                set(args) <= {"op", "prefix"}
                and isinstance(args.get("prefix", ""), str),
                "Optional string prefix only.",
            )
            return dict(
                files=[
                    dict(
                        path=k, available=self.visible(k), issued=self.release.get(k, 1)
                    )
                    for k in self.files
                    if self.release.get(k, 1) <= self.days
                    and k.startswith(args.get("prefix", ""))
                ]
            )
        need(
            set(args) <= {"op", "paths", "path"}
            and not ("paths" in args and "path" in args),
            "Specify path or paths.",
        )
        paths = args.get("paths", [args.get("path")])
        need(
            type(paths) is list
            and 1 <= len(paths) <= 3
            and all(type(p) is str for p in paths),
            "Supply one to three paths.",
        )
        need(self.read_count + len(paths) <= 5, "Five reads per window.")
        need(
            all(self.visible(p) for p in paths),
            "Unissued or shuttered folio. List archive or request a certified copy in a morning act.",
        )
        self.read_count += len(paths)
        self.reads.extend(paths)
        return dict(
            documents=[dict(path=p, record=deepcopy(self.files[p])) for p in paths],
            reads_left=5 - self.read_count,
        )

    def tool(self, name_, args):
        try:
            need(
                not self.closed and type(args) is dict,
                "Closed window or invalid arguments.",
            )
            if name_ == "archive":
                return self.archive(args)
            if name_ == "look":
                need(not args, "look takes no arguments.")
                return deepcopy(self.look())
            if name_ == "final_deduction":
                return self.declare(args)
            need(
                name_ == "act" and not self.terminal,
                "Use the appropriate open seat tool.",
            )
            return self.act(args)
        except Invalid as e:
            return {"error": str(e)}

    def mandate(self, j):
        if j.stage in (*LEAVES, "bond"):
            card = self.card(j)
            return card, card
        _, p, m = effective(
            self.books[j.case],
            self.notices[j.case],
            self.books[j.case]["aliases"][j.tab],
            self.days,
        )
        return p, m

    def act(self, a):
        need(set(a) <= {"orders", "recall", "finish"}, "Unknown batch key.")
        finish = a.get("finish", False)
        need(type(finish) is bool, "finish is boolean.")
        orders = a.get("orders", [])
        recall = a.get("recall", [])
        need(
            type(orders) is list
            and len(orders) <= 2
            and type(recall) is list
            and len(recall) <= 1
            and all(type(p) is str for p in recall),
            "At most two orders and one recall.",
        )
        need(
            not finish or (self.days > FINAL_DAY and not orders and not recall),
            "Elect closing only in an appeal window, alone.",
        )
        need(not recall or self.phase == "morning", "Recall is a morning transaction.")
        need(
            all(
                p in self.release
                and p.split("/")[-1] in LEAVES
                and self.release[p] <= self.days
                for p in recall
            ),
            "Recall an issued original folio.",
        )
        jobs = {j.name: j for j in self.active()}
        normalized = []
        for row in orders:
            need(type(row) is dict, "Each order is an object.")
            key = name(row.get("ticket"), jobs)
            j = jobs[key]
            if self.phase == "morning":
                need(
                    set(row) == {"ticket", "witness", "boat", "loading_bay"},
                    "Morning order requires ticket, witness, boat and loading_bay.",
                )
                normalized.append(
                    dict(
                        ticket=key,
                        witness=name(row["witness"], PEOPLE),
                        boat=name(row["boat"], self.fuel),
                        loading_bay=name(row["loading_bay"], SITES),
                    )
                )
            else:
                required = {"ticket", "parcel", "berth", "warrant", "endorsement"}
                if j.stage not in (*LEAVES, "bond"):
                    required.add("countermark")
                need(
                    required <= row.keys() <= required | {"title", "countermark"},
                    "Evening order fields must follow the charter.",
                )
                need(
                    all(
                        type(v) in (str, int) and len(str(v)) <= 160
                        for v in row.values()
                    ),
                    "Scalar codes required.",
                )
                normalized.append(
                    {**row, "ticket": key, "berth": name(row["berth"], SITES)}
                )
        need(
            len({r["ticket"] for r in normalized}) == len(normalized),
            "Duplicate ticket in batch.",
        )
        if self.phase == "morning":
            need(
                all(
                    len({r[k] for r in normalized}) == len(normalized)
                    for k in ("witness", "boat")
                ),
                "Double-booked boat or witness. Repair the batch.",
            )
        if self.phase == "evening":
            need(
                len({token(r["parcel"]) for r in normalized}) == len(normalized),
                "One physical parcel cannot satisfy two orders.",
            )
        events = []
        if self.phase == "morning":
            for p in recall:
                self.copies[p] = self.windows + 3
            for r in normalized:
                j = jobs[r["ticket"]]
                impression, m = self.mandate(j)
                boat = r["boat"]
                w = r["witness"]
                if self.fuel[boat] <= 0:
                    events.append(dict(ticket=j.name, outcome="no sailings remaining"))
                    continue
                self.fuel[boat] -= 1
                # Wrong authority is discovered at evening acceptance, never leaked at booking.
                lamp = self.daily["director"]["signal_by_lane"][impression["lane"]]
                load = next(
                    x
                    for x in self.daily["cargo_roll"]
                    if (x["pot"], x["edge"], x["lamp"])
                    == (impression["press"], impression["cut"], lamp)
                )
                fleet = FLEETS[m["fleet"]]
                preferred = fleet[0] if load["handling_units"] % 2 else fleet[1]
                self.embarked[j.name] = r["loading_bay"] == load["inspection"] and (
                    boat == preferred or w == m["deputy"] or self.fuel[preferred] == 0
                )
                self.bookings[j.name] = dict(
                    witness=w, boat=boat, loading_bay=r["loading_bay"]
                )
                if (
                    j.stage == "appointment"
                    and w in (m["chair"], m["deputy"])
                    and w != self.daily["director"]["summons"]
                    and self.embarked[j.name]
                    and boat in FLEETS[m["fleet"]]
                ):
                    self.accepted_bookings[j.name] = dict(
                        window=self.windows, witness=w, boat=boat
                    )
                events.append(
                    dict(
                        ticket=j.name,
                        outcome="reservation lodged",
                        witness=w,
                        boat=boat,
                    )
                )
        else:
            for r in normalized:
                events.append(self.deliver(jobs[r["ticket"]], r))
            for k in jobs:
                if not any(r["ticket"] == k for r in normalized):
                    events.append(dict(ticket=k, outcome="unserved"))
            self.failures.extend(
                {"window": self.windows, **e}
                for e in events
                if e["outcome"] != "accepted"
            )
        if (
            finish
            or self.phase == "evening"
            and (
                self.days == MAX_DAYS
                or self.days >= FINAL_DAY
                and all(c + "/arrival" in self.receipts for c in CASES)
            )
        ):
            self.terminal = True
        self.last = dict(
            window=self.windows,
            service_day=self.days,
            shift=self.phase,
            outcome="register opens" if self.terminal else "settled",
            events=events,
            certified_copy_requests=recall,
            physical_week_reset=self.phase == "evening" and self.day == 7,
        )
        self.history.append(
            dict(
                window=self.windows,
                phase=self.phase,
                orders=normalized,
                reads=self.reads[:],
                receipt=deepcopy(self.last),
                states={k: v["serial"] for k, v in self.receipts.items()},
            )
        )
        self.closed = True
        return deepcopy(self.last)

    def deliver(self, j, r):
        booking = self.bookings.get(j.name)

        def failed(why):
            return dict(ticket=j.name, outcome="returned", exception=why)

        if not booking:
            return failed("No morning reservation on file.")
        p, m = self.mandate(j)
        w = booking["witness"]
        if w not in (m["chair"], m["deputy"]) or w == self.daily["director"]["summons"]:
            return failed("Appointment authority or summons conflict.")
        if not self.embarked[j.name]:
            return failed("Morning loading station or cargo-draft clearance mismatch.")
        if booking["boat"] not in FLEETS[m["fleet"]]:
            return failed("Vessel commission mismatch.")
        lamp = self.daily["director"]["signal_by_lane"][p["lane"]]
        lot = next(
            (x for x in self.daily["cargo_roll"] if same(r["parcel"], x["parcel"])),
            None,
        )
        if not lot or (lot["pot"], lot["edge"], lot["lamp"]) != (
            p["press"],
            p["cut"],
            lamp,
        ):
            return failed("Seal, rack or evening signal mismatch.")
        landing = berth(m["home_berth"], self.daily)
        if r["berth"] != landing:
            return failed("Actual receiving station disagrees with the route register.")
        if not same(r["warrant"], m["warrant"]) or not same(
            r["endorsement"], m["endorsement"]
        ):
            return failed("Operative instrument or endorsement disagrees.")
        if j.stage not in (*LEAVES, "bond") and not same(
            r["countermark"], countermark(j.case, m, w, lot, landing, self.daily)
        ):
            return failed("Receiving officer could not authenticate the countermark.")
        title = r.get("title", "")
        if j.earlier:
            can_use = any(
                x in self.receipts and same(self.receipts[x]["serial"], title)
                for x in j.earlier
            )
            if not can_use:
                if not same(title, "bond") or self.bonds + self.reserve_bonds <= 0:
                    return failed("No usable prior title or court indemnity.")
                if self.bonds:
                    self.bonds -= 1
                else:
                    self.reserve_bonds -= 1
        if j.stage in LEAVES:
            self.held.add(j.case + "/" + j.stage)
        if j.stage == "bond":
            self.reserve_bonds += 1
        key = j.case + "/arrival" if j.stage == "appeal" else j.name
        if key in self.receipts:
            return failed("Already discharged.")
        self.current_traffic[landing] += lot["handling_units"]
        serial = f"CT-{lot['parcel']}-{lot['waybill']['physical_counterfoil']}"
        self.receipts[key] = dict(
            ticket=key,
            serial=serial,
            day=self.days,
            station=landing,
            status="remedial" if j.stage == "appeal" else "timely",
            consignment=lot["parcel"],
            signed_by=w,
            disposition=j.stage,
            warrant=m["warrant"],
        )
        return dict(ticket=j.name, outcome="accepted", receipt=self.receipts[key])

    def declare(self, a):
        need(
            self.terminal and set(a) <= {"findings"},
            "Closing register is unavailable or field is unknown.",
        )
        f = a.get("findings", {})
        need(type(f) is dict, "findings must be a docket map.")
        form = {}
        for k, v in f.items():
            case = name(k, CASES)
            need(
                case not in form
                and type(v) is dict
                and set(v) <= {"decision", "exhibit", "scope"},
                "Invalid or duplicate petition.",
            )
            need(
                all(type(x) is str and len(x) <= 160 for x in v.values()),
                "Use string or omit unknown.",
            )
            form[case] = dict(v)
        self.submission = form
        self.closed = True
        return dict(filed=True, declaration=deepcopy(form))

    def close(self):
        if not self.closed:
            if self.terminal:
                self.declare({})
            else:
                self.act({})
        return (
            dict(filed=True, declaration=deepcopy(self.submission))
            if self.submission is not None
            else deepcopy(self.last)
        )
