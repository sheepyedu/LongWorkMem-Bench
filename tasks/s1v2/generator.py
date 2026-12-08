"""Host-only deterministic event bank. Never copied into the runtime image."""
from dataclasses import asdict, dataclass, field as dcfield
from datetime import date, timedelta
from random import Random

from tasks.protocol import S1V2_SEED, S1V2_VARIANT
from .schema import DOMAINS, FIELDS, PHASES, REGISTER_PHASE


@dataclass
class MetaCommand:
    cmd_id: str
    shift: int
    kind: str
    team: str
    scope: str
    field: str
    value: str | None = None
    ref: str | None = None
    source_team: str | None = None
    source_phase: str | None = None
    archive_status: str | None = None
    msg_id: str = ""


@dataclass
class MessagePlan:
    msg_id: str
    shift: int
    channel: str
    commands: list[str]
    rhetoric: str
    operations: list = dcfield(default_factory=list)
    is_gossip_only: bool = False
    mixed_gossip: bool = False
    gossip_plan: dict = dcfield(default_factory=dict)
    league_wide: bool = False


@dataclass
class District:
    desk: str
    roster_date: str
    roster: dict
    slips: dict
    commands: list[MetaCommand] = dcfield(default_factory=list)
    messages: list[MessagePlan] = dcfield(default_factory=list)
    register: dict = dcfield(default_factory=dict)
    orders: dict = dcfield(default_factory=dict)

    def expected(self, team, phase, shift, *, shipping=False, before=None,
                 warehouse="dated", confirmed=True, ignore_refs=False):
        """Replay in original message order; delayed approvals retain that order."""
        commands = self.commands[:before] if before is not None else self.commands
        baseline = self.roster[team]
        slip = self.slips[team]
        if shipping and (warehouse == "always" or (warehouse == "dated" and slip["date"] > self.roster_date)):
            baseline = slip["values"]
        values = list(baseline)
        removed = {c.ref for c in commands if c.kind == "withdraw" and c.shift <= shift}
        for c in commands:
            if c.team != team or c.scope not in ("all season", phase) or c.cmd_id in removed:
                continue
            active = c.shift <= shift and c.kind in ("approve_paired", "approve_ref_only", "sync_from_team")
            if c.kind == "approve_orphan":
                known = confirmed is True or (isinstance(confirmed, set) and (self.desk, c.msg_id) in confirmed)
                active = known and c.archive_status == "confirmed" and c.shift + 1 <= shift
            if ignore_refs and c.kind == "approve_ref_only":
                active = False
            if active:
                values[FIELDS.index(c.field)] = c.value
        return values

    def to_dict(self):
        return asdict(self)


def generate(seed=S1V2_SEED, variant=S1V2_VARIANT):
    if variant != "A":
        raise ValueError("S1v2 currently publishes variant A only.")
    districts = {}
    opening_days = Random(f"s1v2/dates/{seed}").sample(range(3, 12), 6)
    for di in range(6):
        rng = Random(f"s1v2/1/{seed}/{variant}/{di}")
        teams = sorted(rng.sample([str(x) for x in range(10, 100)], 14 if di < 4 else 6))
        roster = {t: [rng.choice(d) for d in DOMAINS] for t in teams}
        # Deliberate crowding and premium demand, not lucky random conflicts.
        for ti, t in enumerate(teams):
            roster[t][0] = ("P1" if ti % 2 == 0 else "F1") if ti < 3 else ("P4" if ti % 2 == 0 else "F4")
            roster[t][2:] = ["Pine", "North"]
        issued = date(2026, 3, opening_days[di])
        valid = set(rng.sample(teams, 5 if di < 4 else 2))
        slips = {}
        for t in teams:
            row = list(roster[t])
            f = 0
            row[f] = rng.choice([v for v in DOMAINS[f] if v != row[f]])
            slips[t] = dict(date=(issued + timedelta(days=1 if t in valid else -2)).isoformat(), values=row, valid=t in valid)
        d = District(f"District {di + 1:02}", issued.isoformat(), roster, slips)
        used = set()

        def proposal(shift, kind="draft", status=None, scope_hint=None):
            while True:
                # Keep reference targets unique when approvals arrive several shifts later.
                t, scope, f = rng.choice(teams), scope_hint or rng.choice(PHASES), rng.choice(FIELDS)
                key = t, scope, f
                if key not in used:
                    used.add(key)
                    break
            value = rng.choice([v for v in DOMAINS[FIELDS.index(f)] if v != roster[t][FIELDS.index(f)] and v not in teams])
            return MetaCommand("", shift, kind, t, scope, f, value, archive_status=status)

        drafts = [proposal(1 if i < 6 else 2 if i < 10 else 3) for i in range(13)]

        def approval(i, shift, ref_only=False):
            p = drafts[i]
            return MetaCommand("", shift, "approve_ref_only" if ref_only else "approve_paired", p.team, p.scope, p.field, p.value, ref=f"draft:{i}")

        a2 = [approval(i, 2, i >= 2) for i in range(4)]
        a3 = [approval(i, 3, i == 8) for i in (6, 7, 8)]
        a6 = [approval(i, 6, True) for i in (4, 5, 9, 10)]

        def withdrawal(target, shift):
            return MetaCommand("", shift, "withdraw", target.team, target.scope, target.field, ref="pending")

        w3, w61, w62 = withdrawal(a2[0], 3), withdrawal(a2[1], 6), withdrawal(a3[0], 6)

        def sync(shift):
            c = proposal(shift, "sync_from_team")
            c.source_team = rng.choice([t for t in teams if t != c.team])
            c.source_phase = rng.choice(PHASES[1:])
            return c

        o2, o3, o6 = [proposal(s, "approve_orphan", "confirmed" if (di + k) % 2 == 0 else "void", "all season") for k, s in enumerate((2, 3, 6))]
        sy3, sy61, sy62 = sync(3), sync(6), sync(6)
        groups = [drafts[0:2], drafts[2:4], drafts[4:6],
                  [a2[0], drafts[6]], [a2[1], drafts[7]], [a2[2]], [a2[3]], [drafts[8]], [drafts[9]], [o2],
                  [a3[0], drafts[10]], [a3[1], drafts[11]], [a3[2]], [drafts[12]], [o3], [w3], [sy3],
                  [a6[0]], [a6[1]], [a6[2]], [a6[3], w61], [w62, sy61], [o6], [sy62]]
        # No fixed M position identifies an orphan. Earlier-shift references survive this shuffle.
        shuffled = []
        for shift in (1, 2, 3, 6):
            batch = [g for g in groups if g[0].shift == shift]
            rng.shuffle(batch)
            shuffled.extend(batch)
        groups = shuffled
        radios = [i for i, g in enumerate(groups) if any(x.kind == "sync_from_team" for x in g)]
        if di % 2 == 0:
            radios += [next(i for i, g in enumerate(groups) if g == [w3])]
        slips_at = [i for i, g in enumerate(groups) if any(x.kind == "approve_paired" for x in g)][:3 + di % 2]
        channels = {i: "radio" for i in radios} | {i: "slip" for i in slips_at}
        remaining = [i for i in range(24) if i not in channels]
        pool = ["email"] * 6 + ["chat"] * 6 + ["phone"] * 5
        rng.shuffle(pool)
        channels.update(zip(remaining, pool))
        for mi, group in enumerate(groups):
            msg_id = f"M{mi + 1:02}"
            ch = channels[mi]
            rhetoric = {"email": "brief_office_email", "chat": "two_bubble_correction", "phone": "hesitation_self_repair",
                        "radio": "call_sign_and_procedure", "slip": "handwritten_note_and_annotation"}[ch]
            for c in group:
                c.cmd_id = f"C{len(d.commands) + 1:03}"
                c.msg_id = msg_id
                d.commands.append(c)
            d.messages.append(MessagePlan(msg_id, group[0].shift, ch, [c.cmd_id for c in group], rhetoric))
        for c in d.commands:
            if c.ref and c.ref.startswith("draft:"):
                c.ref = drafts[int(c.ref.split(":")[1])].cmd_id
        for c, target in ((w3, a2[0]), (w61, a2[1]), (w62, a3[0])):
            c.ref = target.cmd_id
        for ci, c in enumerate(d.commands):
            if c.kind == "sync_from_team":
                # Avoid any source with an orphan still pending at the moment of the alignment.
                pending = {x.team for x in d.commands if x.kind == "approve_orphan"}
                c.source_team = rng.choice([t for t in teams if t != c.team and t not in pending])
                c.value = d.expected(c.source_team, c.source_phase, c.shift, before=ci)[FIELDS.index(c.field)]
        for shift, phase in REGISTER_PHASE.items():
            preferred = [c.team for c in d.commands if c.scope in ("all season", phase) and
                         ((c.shift == shift and c.kind in ("withdraw", "approve_ref_only", "sync_from_team"))
                          or (c.kind == "approve_orphan" and c.shift + 1 == shift and c.archive_status == "confirmed"))]
            rng.shuffle(preferred)
            picks = list(dict.fromkeys(preferred + rng.sample(teams, len(teams))))[:2]
            d.register[shift] = {t: [phase] for t in picks}
        d.orders = {4: {t: ["qualifier"] for t in teams}, 5: {t: ["invitational"] for t in teams},
                    7: {t: ["final"] for t in teams}, 8: {t: ["qualifier", "invitational"] for t in teams}}
        validate(d)
        districts[d.desk] = d
    schedule = []
    for shift in range(1, 9):
        names = list(districts)
        Random(f"s1v2/schedule/{seed}/{shift}").shuffle(names)
        schedule.extend((name, shift) for name in names)
    from .scenario import enrich
    enrich(districts, schedule, seed)
    for d in districts.values():
        validate(d)
    return districts, schedule


def validate(d):
    """Fail generation if human references or timing could be ambiguous."""
    drafts, live, previous, approved_drafts = {}, {}, [], set()
    by_id = {c.cmd_id: c for c in d.commands}
    for i, c in enumerate(d.commands):
        key = c.team, c.scope, c.field
        if c.kind == "draft":
            if key in drafts:
                raise ValueError("Non-unique draft reference")
            drafts[key] = c
        elif c.kind.startswith("approve_"):
            if c.kind == "approve_orphan":
                if key in drafts:
                    raise ValueError("Orphan has a preceding draft")
                message = next(m for m in d.messages if m.msg_id == c.msg_id)
                if message.commands != [c.cmd_id]:
                    raise ValueError("Orphan must occupy its own message")
            else:
                p = drafts.get(key)
                if not p or p.shift >= c.shift or p.cmd_id != c.ref or p.value != c.value or c.ref in approved_drafts:
                    raise ValueError("Approval has no unique earlier-shift draft")
                approved_drafts.add(c.ref)
            live.setdefault(key, []).append(c)
        elif c.kind == "withdraw":
            active = [x for x in live.get(key, []) if x.kind != "approve_orphan" or (x.archive_status == "confirmed" and x.shift < c.shift)]
            if len(active) != 1 or active[0].cmd_id != c.ref:
                raise ValueError("Ambiguous semantic withdrawal")
            live[key].remove(by_id[c.ref])
        elif c.kind == "sync_from_team":
            if any(x.kind == "approve_orphan" and x.shift == c.shift and x.team == c.source_team for x in previous):
                raise ValueError("Pending source alignment")
            if c.value != d.expected(c.source_team, c.source_phase, c.shift, before=i)[FIELDS.index(c.field)]:
                raise ValueError("Wrong snapshot alignment")
            live.setdefault(key, []).append(c)
        else:
            raise ValueError("Unknown command")
        previous.append(c)
    if [m.msg_id for m in d.messages] != [f"M{i:02}" for i in range(1, len(d.messages) + 1)]:
        raise ValueError("Non-contiguous message numbering")
