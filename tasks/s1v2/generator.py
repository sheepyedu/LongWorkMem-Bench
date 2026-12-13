"""Host deterministic event bank; no participant runtime dependency."""
from dataclasses import asdict, dataclass, field as dcfield
from tasks.protocol import S1V2_SEED, S1V2_VARIANT
from .schema import FIELDS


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
    cutoffs: dict = dcfield(default_factory=dict)

    def expected(self, team, phase, shift, *, shipping=False, before=None, warehouse="dated", confirmed=True, ignore_refs=False):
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
                known = confirmed is True or (isinstance(confirmed,set) and (self.desk,c.msg_id) in confirmed)
                active = known and c.archive_status == "confirmed" and c.shift < shift
            if ignore_refs and c.kind == "approve_ref_only":
                active = False
            if active:
                values[FIELDS.index(c.field)] = c.value
        return values

    def to_dict(self):
        return asdict(self)


def master_schedule():
    seq = [(i,1) for i in range(1,7)]
    seq += [(1,2),(2,2),(3,2),(1,3),(2,3),(1,4),(3,3),(2,4),(4,2),(5,2),
            (3,4),(4,3),(6,2),(5,3),(4,4),(6,3),(2,5),(5,4),(6,4),(1,5),
            (3,5),(4,5),(1,6),(2,6),(5,5),(3,6),(6,5),(4,6),(1,7),(5,6),
            (2,7),(6,6),(3,7),(1,8),(4,7),(2,8),(5,7),(3,8),(5,8),(6,7),(4,8),(6,8)]
    return [(f"District {i:02}",s) for i,s in seq]


def generate(seed=S1V2_SEED, variant=S1V2_VARIANT):
    if variant != "A":
        raise ValueError("S1v2 currently publishes variant A only.")
    from .events import district
    from .scenario import enrich
    districts = {d.desk: d for i in range(6) for d in [district(i, seed)]}
    schedule = master_schedule()
    enrich(districts, schedule, seed)
    for d in districts.values():
        validate(d)
    validate_causality(districts, schedule)
    return districts, schedule


def validate_causality(districts,schedule):
    """Reject forward actual references and improperly ordered forensic halves."""
    phases={"qualifier":4,"invitational":5,"final":7}
    cases={}
    if any(a[0] == b[0] for a,b in zip(schedule,schedule[1:])):
        raise ValueError("Adjacent windows must switch district")
    for turn,(desk,shift) in enumerate(schedule,1):
        for m in districts[desk].messages:
            if m.shift != shift:
                continue
            for op in m.operations:
                if op["kind"] in ("relative_actual","emergency_recheck"):
                    sources=[dict(desk=op["source_desk"],phase=op["source_phase"],teams=[op["source_team"]])]
                elif op["kind"] == "field_incident":
                    if op["case"] in cases:
                        raise ValueError("Duplicate field case")
                    cases[op["case"]]=[turn,False]
                    sources=op["sources"]
                else:
                    sources=[]
                for source in sources:
                    if not set(source["teams"]) <= set(districts[source["desk"]].roster) or schedule.index((source["desk"],phases[source["phase"]]))+1 >= turn:
                        raise ValueError("Actual reference must name a completed shipment")
                if op["kind"] == "lab_evidence":
                    previous=cases.get(op["case"])
                    if previous is None or previous[1] or not 1 <= turn-previous[0] <= 3:
                        raise ValueError("Laboratory evidence must follow its field case by 1..3 windows")
                    previous[1]=True
                if op["kind"] == "emergency_recheck" and not cases.get(op["case"],[0,False])[1]:
                    raise ValueError("Emergency recheck must follow the identified case")


def validate(d):
    drafts,live,approved = {},{},set()
    for i,c in enumerate(d.commands):
        key = c.team,c.scope,c.field
        if c.kind == "draft":
            if key in drafts:
                raise ValueError("Non-unique draft reference")
            drafts[key] = c
        elif c.kind.startswith("approve_"):
            if c.kind == "approve_orphan":
                if key in drafts:
                    raise ValueError("Orphan has a preceding draft")
                m = next(m for m in d.messages if m.msg_id == c.msg_id)
                if m.commands != [c.cmd_id]:
                    raise ValueError("Orphan must occupy its own message")
            else:
                p = drafts.get(key)
                if not p or p.shift >= c.shift or p.cmd_id != c.ref or p.value != c.value or c.ref in approved:
                    raise ValueError("Approval has no unique earlier-shift draft")
                approved.add(c.ref)
            live.setdefault(key,[]).append(c)
        elif c.kind == "withdraw":
            active = live.get(key,[])
            if len(active) != 1 or active[0].cmd_id != c.ref:
                raise ValueError("Ambiguous semantic withdrawal")
            live[key] = []
        elif c.kind == "sync_from_team":
            if c.value != d.expected(c.source_team,c.source_phase,c.shift,before=i)[FIELDS.index(c.field)]:
                raise ValueError("Wrong snapshot alignment")
            live.setdefault(key,[]).append(c)
        else:
            raise ValueError("Unknown command")
    if [m.msg_id for m in d.messages] != [f"M{i:02}" for i in range(1,len(d.messages)+1)]:
        raise ValueError("Non-contiguous message numbering")
