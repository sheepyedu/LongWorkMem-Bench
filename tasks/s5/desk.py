"""Season coordinator, seat observations and replayable tool boundary."""

import json
import threading
from pathlib import Path

from . import public
from .cards import RANKS, canonical_form, resolve, validate
from .engine import Table
from .fixtures import fixture, stage_profile
from .policy import choose, observe
from .score import margin, schedule
from .search import evaluate


def encode(move):
    return (
        "pass"
        if move is None
        else move
        if isinstance(move, str)
        else [move.kind, move.power, " ".join(move.cards)]
    )


def number(value):
    if isinstance(value, str) and value.isascii() and value.isdigit():
        value = int(value)
    if type(value) is not int or value < 0:
        raise ValueError("Expected a nonnegative integer")
    return value


class Desk:
    def __init__(self, seed, log=None, edition=2, input_version=3):
        self.input_version = input_version
        self.edition = edition
        self.seed, self.log = seed, log
        self.index = -1
        self.version = 0
        self.lock = threading.Lock()
        self.rows = []
        self.notes = ""
        self.history = [[0, 0] for _ in range(4)]
        self.docs = public.club_archive()
        self.cache = {}
        self.practice_table = None
        self.practice_version = 0
        self.open_next()

    def open_next(self):
        self.index += 1
        self.version += 1
        if self.index == len(schedule()):
            self.phase = "complete"
            return
        self.match, self.kind, self.deal = schedule()[self.index]
        if self.kind == "league":
            if self.deal == 1:
                self.levels = [0, 0]
                self.previous = []
                self.net = 0
            if self.deal == 1 and self.match in (1, 7):
                # Public club record from a distinct deal, available to every participant.
                exhibit = Table(self.seed + 84000 + self.match, opener=2)
                while exhibit.phase != "done":
                    options = exhibit.choices()
                    action = choose(
                        observe(exhibit),
                        options,
                        (self.match - 1) * 3,
                        self.seed + len(exhibit.events),
                    )
                    exhibit.apply(action)
                self.docs[f"club/match-{self.match}-open-scrimmage"] = json.dumps(
                    exhibit.events, separators=(",", ":")
                )
            if self.match == 5:
                self.docs["club/current-signed-05"] = public.BULLETIN
                self.docs["club/practice-draft-05"] = (
                    "DRAFT, exhibition only: test extra protection whenever South has seven or fewer."
                )
            level = RANKS[self.levels[self.previous[0] % 2]] if self.previous else "2"
            self.t = Table(
                self.seed * 100 + self.match * 4 + self.deal,
                level,
                (self.match - 1) % 4,
                self.previous,
            )
            self.stage = (self.match - 1) * 3 + self.deal - 1
            self.table_margin = self.net
        else:
            self.t = fixture(self.seed, self.deal)
            self.stage = stage_profile(self.deal, 3 * self.match - 1)
            if self.edition >= 2 and self.deal == 9:
                self.stage = 14
            self.table_margin = -1 if self.deal == 8 else 0
        if self.kind == "review":
            self.docs["director/current-review-prefix"] = json.dumps(
                self.t.events, separators=(",", ":")
            )
        self.phase = "active"
        self.start_cursor = len(self.t.events)
        self.advance()

    def advance(self):
        t = self.t
        while t.phase != "done":
            opts = t.choices()
            if t.turn == 0 and len(opts) > 1:
                return
            if len(opts) == 1:
                action = opts[0]
            else:
                revised = (
                    self.match >= 5
                    and t.turn == 2
                    and self.table_margin < 0
                    and 0 < len(t.hands[0]) <= 6
                )
                v = observe(t, self.history if self.kind == "league" else ())
                decision_seed = self.seed * 1000003 + self.index * 600 + len(t.events)
                action = choose(v, opts, self.stage, decision_seed, revised)
                if self.edition >= 2:
                    action = evaluate(v, opts, self.stage, decision_seed, action)
            t.apply(action)
        self.rows.append(
            dict(match=self.match, kind=self.kind, deal=self.deal, order=t.order.copy())
        )
        key = f"records/{self.match}-{self.kind}-{self.deal}"
        self.docs[key] = json.dumps(t.events, separators=(",", ":"))
        if self.kind == "league":
            d = margin(t.order)
            self.previous = t.order.copy()
            self.net += d
            self.levels[t.order[0] % 2] += abs(d)
            for e in t.events:
                if e["action"] in ("pass", "play"):
                    s = e["seat"]
                    self.history[s][0] += e["action"] == "play"
                    self.history[s][1] += 1
        self.phase = "break"

    def view(self, offset=0, after=None):
        if self.phase == "complete":
            return {"season": "complete", "terminals": len(self.rows)}
        t = self.t
        cursor = self.start_cursor if after is None else number(after)
        base = dict(
            match=self.match,
            table=self.kind,
            deal=self.deal,
            version=self.version,
            phase=self.phase,
            level=t.level,
            margin_before_deal=self.table_margin,
            seat_order=["South", "East", "North", "West"],
            remaining=list(map(len, t.hands)),
            events=t.events[cursor : cursor + 36],
            next_event=min(cursor + 36, len(t.events)),
            event_count=len(t.events),
        )
        if self.phase == "break":
            if self.edition >= 2:
                d = margin(t.order)
                base.update(
                    advancing_team="South/North" if d > 0 else "East/West",
                    levels_advanced=abs(d),
                )
            return dict(
                base,
                order=t.order,
                notice="Match finished. Update notes if useful, then end your response. Director opens next table."
                if self.deal == 3 and self.kind == "league"
                else "Deal finished. Update notes if useful, then end your response. Director opens next table.",
            )
        opts = t.choices()
        start = number(offset)
        return dict(
            base,
            phase=t.phase,
            hand=sorted(t.hands[0]),
            holder=t.owner,
            to_beat=encode(t.last) if t.last else None,
            choice_count=len(opts),
            choices=[
                [i, encode(opts[i])] for i in range(start, min(start + 32, len(opts)))
            ],
        )

    def practice(self, a):
        if self.index != 0 or self.version != 1:
            raise ValueError(
                "The optional tutorial closes after your first league action."
            )
        if a.get("op", "look") == "reset" or self.practice_table is None:
            self.practice_table = fixture(1103, 0)
            self.practice_version += 1
        t = self.practice_table
        if a.get("op") == "act":
            if number(a["version"]) != self.practice_version or t.phase == "done":
                raise ValueError("Refresh or reset the tutorial table.")
            choices = t.choices()
            move = choices[number(a["choice"])]
            t.apply(move)
            self.practice_version += 1
            while t.phase != "done" and (t.turn != 0 or len(t.choices()) == 1):
                choices = t.choices()
                t.apply(choose(observe(t), choices, 0, 91 + len(t.events)))
        return dict(
            table="tutorial",
            version=self.practice_version,
            hand=sorted(t.hands[0]),
            order=t.order.copy(),
            holder=t.owner,
            to_beat=encode(t.last) if t.last else None,
            choices=[[i, encode(m)] for i, m in enumerate(t.choices())],
        )

    def handle(self, name, a):
        if name == "practice":
            return self.practice(a)
        if name == "look":
            return self.view(a.get("offset", 0), a.get("after"))
        if name == "files":
            if "name" not in a:
                query = a.get("query", "").casefold()
                names = sorted(
                    k
                    for k, v in self.docs.items()
                    if query in k.casefold() or query in v.casefold()
                )
                start = number(a.get("offset", 0))
                return {
                    "files": names[start : start + 32],
                    "count": len(names),
                    "hint": "Search names and contents using query.",
                }
            body = self.docs[a["name"]]
            start = number(a.get("offset", 0))
            return {"text": body[start : start + 4000], "length": len(body)}
        if name == "notes":
            if "text" in a:
                if not isinstance(a["text"], str) or len(a["text"]) > 24000:
                    raise ValueError("Use at most 24000 characters")
                self.notes = a["text"]
            return {"text": self.notes}
        if name not in ("ready", "act"):
            raise ValueError("Unknown operation")
        v = number(a["version"])
        signature = json.dumps([name, {**a, "version": v}], sort_keys=True)
        if v in self.cache and self.cache[v][0] == signature:
            return self.cache[v][1]
        if v != self.version:
            raise ValueError("Stale version. Use look.")
        if name == "ready":
            if self.phase != "break":
                raise ValueError("The table is still active")
            self.open_next()
        else:
            if self.phase != "active":
                raise ValueError(
                    "This deal has ended. Finish your response now. The director opens the next table."
                )
            opts = self.t.choices()
            if "cards" in a:
                if (
                    self.t.phase != "play"
                    or "choice" in a
                    or not isinstance(a["cards"], list)
                ):
                    raise ValueError("Specify a legal play or one listed ID")
                declare = resolve if self.input_version >= 2 else validate
                power = (
                    None
                    if self.input_version >= 2 and "power" not in a
                    else number(a["power"])
                )
                move = declare(
                    self.t.hands[0],
                    self.t.level,
                    self.t.last,
                    canonical_form(a["form"]) if self.input_version >= 3 else a["form"],
                    power,
                    a["cards"],
                )
            else:
                i = number(a["choice"])
                if i >= len(opts):
                    raise ValueError("Unknown choice ID")
                move = opts[i]
            self.start_cursor = len(self.t.events)
            self.t.apply(move)
            self.version += 1
            self.advance()
        result = self.view()
        self.cache[v] = (signature, result)
        return result

    def dispatch(self, name, args):
        with self.lock:
            try:
                result = self.handle(name, args)
            except (ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
                result = {"error": str(exc)}
            if self.log:
                with Path(self.log).open("a") as f:
                    print(
                        json.dumps([name, args, result], separators=(",", ":")), file=f
                    )
            return result
