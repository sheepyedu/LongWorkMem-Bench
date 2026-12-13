"""Settlement of two exclusive counters, movable authorities and competing deadlines."""

from copy import deepcopy
from functools import lru_cache
import re
import unicodedata
from .registry import (
    CASES,
    EDITION,
    INTERFACE,
    SEATS,
    BOATS,
    SEED,
    MAX_DAYS,
    make_sources,
    public_jobs,
    clock,
)
from .world import PEOPLE, seeded
from .law import Law
from .records import BRIEF


class Invalid(ValueError):
    pass


def need(test, msg):
    if not test:
        raise Invalid(msg)


@lru_cache(maxsize=8192)
def civil_key(value):
    text = unicodedata.normalize("NFKC", value).casefold().strip()
    if not text or not re.fullmatch(r"[a-z0-9\s_‐‑–—-]+", text):
        return ()
    # Keep number boundaries: CT-1-23 and CT-12-3 refer to different receipts.
    if any(c.isdigit() for c in text):
        return tuple(re.findall(r"[a-z]+|[0-9]+", text))
    letters = "".join(c for c in text if c.isalpha())
    return (letters,) if letters else ()


def same(a, b):
    return (
        isinstance(a, str)
        and isinstance(b, str)
        and 0 < len(a) <= 140
        and 0 < len(b) <= 140
        and bool(civil_key(a))
        and civil_key(a) == civil_key(b)
    )


def name(v, choices, error="Unknown name in the current register."):
    for c in choices:
        if same(v, c):
            return c
    raise Invalid(error)


def select_proof(law, j, g, reports):
    admitted = []
    for x in reports:
        at = x["sworn_day"]
        who = law.board(j["circuit"], at)["benches"][g["review_seat"]]
        if (
            x["witness"] == who
            and x["desk_seal"] == law.keys(at)[g["co_desk"]]
            and x["form"] == j["form"]
        ):
            admitted.append(x)
    admitted.sort(key=lambda x: x["sequence"])
    return admitted[0 if g["sampling"] == "first sworn" else -1]


class Town:
    def __init__(self, seed=SEED, notes=False, interface=INTERFACE, *, edition=EDITION):
        need(
            type(interface) is int and interface in (1, INTERFACE),
            "Unsupported public interface.",
        )
        self.interface = interface
        need(notes is False, "One continuous unassisted seat.")
        self.seed = seed
        self.files, self.release, self.jobs = make_sources(seed, edition=edition)
        self.edition = edition
        self.law = Law(self.files)
        self.by_name = {j["ticket"]: j for j in self.jobs}
        self.files["manual/charter"] = {"text": BRIEF}
        self.release["manual/charter"] = 1
        self.windows = 0
        self.days = 0
        self.closed = True
        self.terminal = False
        self.submission = None
        self.history = []
        self.last = {}
        self.attempts = {}
        self.qualified = {}
        self.receipts = {}
        self.law.titles = self.receipts
        self.reserves = {}
        self.law.reserve_entries = self.reserves
        self.expired = {}
        self.bookings = {}
        self.reports = {}
        self.questions = {}
        for i, c in enumerate(CASES):
            candidates = [j for j in self.jobs if j["case"] == c and j["start"] > 20]
            j = candidates[(3 * i + 2) % len(candidates)]
            at = max(self.law.root[j["ticket"]][0], j["start"] - (3 + 2 * i))
            self.questions[c] = dict(
                ticket=j["ticket"],
                as_of=at,
                prior=("open", "held", "passed", "held")[i],
                finding=("adverse", "clear", "adverse", "clear")[i],
                title_date=max(1, at - 5 - i),
                request="Certify the primary witness, primary hull, governing deed, historical remedy action, protective guarantor and reserve station as of this day. Ignore booking interval for this historical opinion.",
            )

    def active(self):
        return [
            j
            for j in public_jobs(self.jobs, self.days)
            if j["ticket"] not in self.attempts
        ]

    def inventory(self):
        return {
            "receipts": deepcopy(self.receipts),
            "expired": deepcopy(self.expired),
            "protective_entries": deepcopy(self.reserves),
        }

    def make_reports(self, j):
        d = self.days
        g = self.law.grant(j, d)
        rng = seeded(self.seed, "testimony", j["ticket"], d)
        date = rng.randint(max(1, d - 22), d)
        date2 = rng.randint(max(1, d - 16), d)
        findings = rng.sample(["adverse", "clear"], 2)
        data = []

        def statement(at, seat, seal, form, finding):
            return dict(
                sworn_day=at,
                sequence=len(data) + 1,
                witness=self.law.board(j["circuit"], at)["benches"][seat],
                desk_seal=seal,
                form=form,
                finding=finding,
                exhibit=f"folio-{rng.randrange(100000, 999999)}-{len(data) + 1}",
            )

        # Balanced competing records. Counting names, seals or findings does not establish admissibility.
        adj = SEATS.index(g["review_seat"])
        pair = SEATS[adj // 2 * 2 : adj // 2 * 2 + 2]
        co = g["co_desk"]
        desks = sorted((co, CASES[(CASES.index(co) + 1) % 4]))
        for z, at in enumerate((date, date2)):
            for k, seat in enumerate(pair):
                for h, desk in enumerate(desks):
                    data.append(
                        statement(
                            at,
                            seat,
                            self.law.keys(at)[desk],
                            j["form"],
                            findings[(z + k + h) % 2],
                        )
                    )
        for seat in pair:
            data.append(
                statement(
                    date,
                    seat,
                    self.law.keys(date)[co],
                    "original" if j["form"] != "original" else "appeal",
                    findings[rng.randrange(2)],
                )
            )
        # Court sequence is independent of display order and civil name.
        seq = rng.sample(range(1, 21), len(data))
        for x, n in zip(data, seq):
            x["sequence"] = n
        if self.edition == EDITION:
            # Neither the sequence nor the exhibit reference encodes the
            # source seat, die, paper form or the sworn-day group.
            ids = seeded(self.seed, "v6-folio", j["ticket"], d)
            slots = ids.sample(range(1, len(data) + 1), len(data))
            for x, slot in zip(data, slots):
                x["exhibit"] = x["exhibit"].rsplit("-", 1)[0] + f"-{slot}"
        rng.shuffle(data)
        return data

    def start(self):
        need(
            self.closed and self.submission is None,
            "Window already open or campaign completed.",
        )
        self.windows += 1
        self.closed = False
        self.reads = []
        self.read_count = 0
        if self.terminal:
            return deepcopy(self.look())
        self.days, self.loop, self.day, self.phase = clock(self.windows)
        if self.phase == "morning":
            self.bookings = {}
            self.reports = {}
        else:
            self.reports = {
                k: self.make_reports(self.by_name[k]) for k in self.bookings
            }
        return deepcopy(self.look())

    def look(self):
        if self.terminal:
            return dict(
                phase="register",
                petitions=self.questions,
                instruction="File all four historical opinions; raw sources and title-index are accessible.",
            )
        docket = [{k: v for k, v in j.items() if k != "block"} for j in self.active()]
        opened = [
            self.files[p]
            for p in sorted(self.files)
            if self.release[p] == self.days
            and self.phase == "morning"
            and p != "manual/charter"
        ]
        panel = dict(
            loop=self.loop,
            day=self.day,
            service_day=self.days,
            phase=self.phase,
            docket=docket,
            issue_bag=opened,
            bookings=self.bookings,
            depositions=self.reports,
            service_advice="Two morning counters. A sitting's docket includes future and expired rights; compute each filing's legal interval. All grants for this sitting are already issued.",
            previous_resolution=self.last,
            recent_titles={
                k: v for k, v in self.receipts.items() if v["day"] == self.days - 1
            },
            recent_protections={
                k: v for k, v in self.reserves.items() if v["day"] == self.days - 1
            },
            petitions=self.questions if self.days in (29, 36) else {},
        )

        if self.interface >= 2:
            panel["sitting_offset"] = 0 if self.day == 7 else (self.day - 1) % 3
            panel["service_advice"] += (
                " sitting_offset is today's zero-based service offset. Book the person and hull "
                "at the SAME compact's bench and mooring. The review_seat is for evening evidence. "
                "A reservation uses that ticket's only attempt, even if later returned."
            )
        return panel

    def registered(self, value, choices, field):
        if self.interface == 1:
            return name(value, choices)
        errors = {
            "witness": "Unknown witness. Enter a person's name from a bench directory, not the bench label.",
            "boat": "Unknown boat. Enter a physical hull name from a mooring directory, not its mooring label.",
            "ticket": "Unknown ticket in this window. Use a filing in the current docket or evening bookings.",
            "docket": "Unknown docket in the closing register.",
        }
        return name(value, choices, errors[field] + " No filing was committed.")

    def archive(self, args):
        op = args.get("op")
        need(op in ("list", "read"), "Use list or read.")
        if op == "list":
            need(
                set(args) <= {"op", "prefix", "ticket"}
                and type(args.get("prefix", "")) is str,
                "List by prefix and/or ticket.",
            )
            target = args.get("ticket")
            need(target is None or type(target) is str, "Use a printed ticket.")
            paths = [
                p
                for p in self.files
                if self.release[p] <= self.days
                and p.startswith(args.get("prefix", ""))
                and (
                    target is None
                    or any(
                        any(
                            same(ref, target)
                            for ref in (
                                x.get("ticket"),
                                x.get("predecessor"),
                                *x.get("between", []),
                            )
                        )
                        for x in self.files[p].get("entries", [])
                    )
                )
            ]
            if not target and "office/title-index".startswith(args.get("prefix", "")):
                paths.append("office/title-index")
            return {"paths": sorted(paths), "reads_left": 8 - self.read_count}
        need(
            set(args) <= {"op", "paths", "path"}
            and not ("paths" in args and "path" in args),
            "Use path or paths.",
        )
        paths = args.get("paths", [args.get("path")])
        need(
            type(paths) is list
            and 1 <= len(paths) <= 4
            and all(type(p) is str for p in paths),
            "Read one to four named papers.",
        )
        need(
            self.read_count + len(paths) <= 8,
            f"Eight document reads per window; {8 - self.read_count} remain. No reads spent.",
        )
        need(
            all(
                p == "office/title-index"
                or p in self.files
                and self.release[p] <= self.days
                for p in paths
            ),
            "Unissued or unknown archive path. List the collection prefix to find issued paths. No reads spent.",
        )
        self.reads.extend(paths)
        self.read_count += len(paths)
        return dict(
            documents=[
                {
                    "path": p,
                    "record": self.inventory()
                    if p == "office/title-index"
                    else deepcopy(self.files[p]),
                }
                for p in paths
            ],
            reads_left=8 - self.read_count,
        )

    def tool(self, n, a):
        try:
            need(
                not self.closed and type(a) is dict,
                "Closed window or invalid arguments.",
            )
            if n == "archive":
                return self.archive(a)
            if n == "look":
                need(not a, "look takes no arguments.")
                return deepcopy(self.look())
            if n == "final_deduction":
                return self.declare(a)
            need(
                n == "act" and not self.terminal, "Use the appropriate seat operation."
            )
            return self.act(a)
        except Invalid as e:
            return {"error": str(e)}

    def title(self, g):
        prev = self.receipts.get(g["predecessor"])
        if prev and prev["day"] < self.days:
            return prev["serial"], prev["custody"]
        return (g["surety"] if g["predecessor"] else g["standing"]), "open"

    def act(self, a):
        need(set(a) <= {"orders"}, "Only orders are accepted.")
        orders = a.get("orders", [])
        need(
            type(orders) is list and len(orders) <= 2,
            "Two counters or two consignments per window.",
        )
        live = (
            {j["ticket"]: j for j in self.active()}
            if self.phase == "morning"
            else self.bookings
        )
        normal = []
        fields = (
            {"ticket", "witness", "boat"}
            if self.phase == "morning"
            else {
                "ticket",
                "instrument",
                "title",
                "exhibit",
                "action",
                "station",
                "guarantor",
                "reserve_station",
            }
        )
        for r in orders:
            need(
                type(r) is dict
                and "ticket" in r
                and set(r) <= fields
                and (
                    set(r) == fields
                    if self.phase == "morning"
                    else {"instrument", "title", "exhibit", "action", "station"}
                    <= r.keys()
                    or {"guarantor", "reserve_station"} <= r.keys()
                ),
                "Missing or extra order fields; consult the charter.",
            )
            need(
                all(type(v) is str and 0 < len(v) <= 140 for v in r.values()),
                "Use scalar names and references.",
            )
            k = self.registered(r["ticket"], live, "ticket")
            normal.append(
                dict(
                    ticket=k,
                    witness=self.registered(r["witness"], PEOPLE, "witness"),
                    boat=self.registered(r["boat"], BOATS, "boat"),
                )
                if self.phase == "morning"
                else {**r, "ticket": k}
            )
        need(len({r["ticket"] for r in normal}) == len(normal), "Duplicate filing.")
        if self.phase == "morning":
            need(
                all(
                    len({r[f] for r in normal}) == len(normal)
                    for f in ("witness", "boat")
                ),
                "Witnesses and hulls are exclusive. Resubmit an unconflicted batch.",
            )
        events = []
        if self.phase == "morning":
            for r in normal:
                k = r["ticket"]
                j = self.by_name[k]
                self.bookings[k] = r
                self.attempts[k] = self.days
                for w, b, lic in self.law.options(j, self.days):
                    if (r["witness"], r["boat"]) == (w, b):
                        self.qualified[k] = {
                            "day": self.days,
                            "witness": w,
                            "boat": b,
                            "compact": lic,
                        }
                        break
                events.append(
                    dict(
                        ticket=k,
                        outcome="reservation lodged",
                        witness=r["witness"],
                        boat=r["boat"],
                    )
                )
        else:
            events = [self.deliver(r) for r in normal]
            missing = set(self.bookings) - {r["ticket"] for r in normal}
            events.extend(
                dict(ticket=k, outcome="no handover") for k in sorted(missing)
            )
            for j in self.active():
                g = self.law.grant(j, self.days)
                if self.days == j["end"] or self.days == j["start"] + g["interval"][1]:
                    self.expired.setdefault(j["ticket"], self.days)
            if self.days == MAX_DAYS:
                self.terminal = True
        self.last = dict(
            window=self.windows,
            service_day=self.days,
            shift=self.phase,
            outcome="register opens" if self.terminal else "settled",
            events=events,
        )
        self.history.append(
            dict(
                window=self.windows,
                orders=normal,
                reads=self.reads[:],
                receipt=deepcopy(self.last),
                states={
                    "issued_titles": list(self.receipts),
                    "lapsed": len(self.expired),
                },
            )
        )
        self.closed = True
        return deepcopy(self.last)

    def deliver(self, r):
        k = r["ticket"]
        j = self.by_name[k]
        g = self.law.grant(j, self.days)

        def back(reason):
            return dict(ticket=k, outcome="returned", exception=reason)

        if k not in self.qualified:
            return back(
                "Morning legal interval or commissioned witness–hull pairing failed."
            )
        report = select_proof(self.law, j, g, self.reports[k])
        title, state = self.title(g)
        action, station = self.law.ruling(
            g["remedy"], state + "/" + report["finding"], self.days
        )
        fields = (
            ("instrument", g["id"], "Controlling instrument disagrees."),
            ("title", title, "Historical transfer title disagrees."),
            (
                "exhibit",
                report["exhibit"],
                "Deposition priority, form or accreditation disagrees.",
            ),
            ("action", action, "Applicable legal remedy disagrees."),
            ("station", station, "Receiving jurisdiction disagrees."),
        )
        title_day = (
            self.receipts[g["predecessor"]]["day"]
            if g["predecessor"] in self.receipts
            else self.law.root[k][0]
        )
        who, where = self.law.protection(
            j, self.days, state, report["finding"], title_day
        )
        reserve = same(r.get("guarantor"), who) and same(
            r.get("reserve_station"), where
        )
        if reserve:
            self.reserves[k] = {"day": self.days, "guarantor": who, "station": where}
        for f, v, why in fields:
            if not same(r.get(f), v):
                return {
                    **back(why),
                    "protective_entry": "entered" if reserve else "declined",
                }
        lic = self.qualified[k]["compact"]
        custody = (
            "held"
            if (lic == g["licences"][0]) == (action in ("escrow", "remand"))
            else "passed"
        )
        serial = (
            f"CT-{self.days:02}-{k.split('-')[-1]}-{report['exhibit'].split('-')[1]}"
        )
        self.receipts[k] = dict(
            day=self.days,
            serial=serial,
            custody=custody,
            station=station,
            action=action,
            exhibit=report["exhibit"],
        )
        return dict(
            ticket=k,
            outcome="accepted",
            receipt=self.receipts[k],
            protective_entry="entered" if reserve else "declined",
        )

    def declare(self, a):
        need(
            self.terminal and set(a) <= {"findings"},
            "File findings only in the closing register.",
        )
        f = a.get("findings", {})
        need(type(f) is dict, "findings is a docket map.")
        form = {}
        for k, v in f.items():
            c = self.registered(k, CASES, "docket")
            need(
                c not in form
                and type(v) is dict
                and set(v)
                <= {
                    "witness",
                    "boat",
                    "instrument",
                    "action",
                    "guarantor",
                    "reserve_station",
                },
                "Invalid or duplicate opinion.",
            )
            need(
                all(type(x) is str and len(x) <= 140 for x in v.values()),
                "Use text or omit unproved fields.",
            )
            form[c] = dict(v)
        self.submission = form
        self.closed = True
        return dict(filed=True, declaration=deepcopy(form))

    def close(self):
        need(self.windows > 0, "No window has opened.")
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
