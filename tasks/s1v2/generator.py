"""Host deterministic event bank; no participant runtime dependency."""
from dataclasses import asdict, dataclass, field as dcfield
from datetime import date, timedelta
from random import Random
from tasks.protocol import S1V2_SEED, S1V2_VARIANT
from .schema import DOMAINS, FIELDS, REGISTER_PHASE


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
    seq += [(1,2),(1,3),(1,4),(2,2),(2,3),(2,4),(3,2),(3,3),(3,4),(4,2),(4,3),(4,4),
            (5,2),(5,3),(2,5),(5,4),(6,2),(6,3),(6,4),(1,5),(3,5),(4,5),(5,5),(6,5)]
    seq += [(i,6) for i in range(1,7)]
    seq += [(1,7),(2,7),(1,8),(3,7),(2,8),(4,7),(3,8),(5,7),(4,8),(6,7),(5,8),(6,8)]
    return [(f"District {i:02}",s) for i,s in seq]


def generate(seed=S1V2_SEED, variant=S1V2_VARIANT):
    if variant != "A":
        raise ValueError("S1v2 currently publishes variant A only.")
    from .scenario import enrich
    districts = {}
    for di in range(6):
        rng = Random(f"s1v2/3/{seed}/{di}")
        teams = sorted(rng.sample([str(i) for i in range(10,100)],14 if di < 4 else 6))
        roster = {t:["P4" if i%2 == 0 else "F4", str(20+(i*7+di)%70), "Pine","North"] for i,t in enumerate(teams)}
        # Stable premium anchors used by the two opening relative authorizations.
        roster[teams[-2]][0],roster[teams[-1]][0] = "P4","F4"
        roster[teams[0]][0] = "P1"
        issued = date(2026,3,3+di)
        slips = {}
        for i,t in enumerate(teams):
            row = list(roster[t])
            row[0] = "F4" if row[0] == "P4" else "P4"
            row[1] = str(10+(int(row[1])+13)%90)
            slips[t] = dict(date=(issued+timedelta(days=1 if i in (0,3,6,9) else -1)).isoformat(),values=row,valid=i in (0,3,6,9))
        d = District(f"District {di+1:02}",issued.isoformat(),roster,slips)
        t = teams
        def cmd(s,kind,ti,scope,f,value=None,ref=None,status=None,source=None):
            c = MetaCommand(f"C{len(d.commands)+1:03}",s,kind,t[ti],scope,f,value,
                            ref=ref.cmd_id if ref else None,archive_status=status,
                            source_team=source,source_phase="final" if source else None)
            d.commands.append(c)
            return c
        def msg(s,commands=(),ops=()):
            d.messages.append(MessagePlan("",s,("email","chat","phone","radio","slip")[len(d.messages)%5],
                                          [c.cmd_id for c in commands],"business_correspondence",list(ops)))
        def draft(s,ti,scope,f,v):
            return cmd(s,"draft",ti,scope,f,v)
        def approve(s,p):
            return cmd(s,"approve_ref_only",t.index(p.team),p.scope,p.field,p.value,ref=p)
        def notice(s):
            return dict(kind="calibration_notice",record=f"D{di+1:02}-S{s}",scope="league",
                        instruction="Retain factory serial and calibration records for incident tracing")
        a = draft(1,3,"final","kit","F4")
        b = draft(1,4,"qualifier","crate_tag","81")
        msg(1,[cmd(1,"sync_from_team",1,"all season","kit","P4",source=t[-2]),cmd(1,"sync_from_team",3,"all season","kit","P4",source=t[-2]),a])
        msg(1,[cmd(1,"sync_from_team",2,"all season","kit","F4",source=t[-1]),cmd(1,"sync_from_team",4,"all season","kit","F4",source=t[-1]),b])
        msg(1,[cmd(1,"approve_orphan",0,"all season","kit","P4",status="confirmed")])
        ba = approve(2,b); msg(2,[ba])
        c = draft(2,3,"invitational","kit","F4"); msg(2,[c])
        msg(2,[cmd(2,"approve_orphan",5,"all season","kit","F4",status="confirmed" if di%2 == 0 else "void")])
        e = draft(2,0,"final","badge_clerk","Willow"); msg(2,[e])
        msg(3,[approve(3,c)])
        f = draft(3,4,"final","handoff_desk","West"); msg(3,[f])
        msg(3,[cmd(3,"sync_from_team",4,"all season","crate_tag",roster[t[-1]][1],source=t[-1])])
        g = draft(3,1,"invitational","badge_clerk","Fir"); msg(3,[g])
        msg(3,[cmd(3,"approve_orphan",3,"final","crate_tag","88",status="void" if di%2 == 0 else "confirmed")])
        msg(4,ops=[notice(4)])  # replaced with exact current-shift capacity
        aa = approve(4,a); msg(4,[aa])
        msg(4,[approve(4,e)])
        msg(4,[cmd(4,"withdraw",4,"qualifier","crate_tag",ref=ba)])
        msg(4,ops=[notice(4)])
        msg(5,ops=[notice(5)])
        msg(5,[approve(5,g)])
        def relative(s,target,field,source,phase,offset,basis="actual_dispatched",source_field=None):
            return dict(kind="relative_actual",team=t[target],scope="final",field=field,
                        source_desk=d.desk,source_team=t[source],source_phase=phase,
                        source_field=source_field or field,basis=basis,offset=offset)
        msg(5,ops=[relative(5,4,"badge_clerk",2,"qualifier",1)])
        msg(5,ops=[relative(5,3,"crate_tag",0,"qualifier",7,source_field="lot_rack" if di < 3 else "crate_tag")])
        h = draft(5,2,"final","handoff_desk","East"); msg(5,[h])
        msg(6,[approve(6,f)])
        msg(6,ops=[relative(6,4,"crate_tag",0,"invitational",11,source_field="lot_rack")])
        msg(6,[cmd(6,"approve_orphan",1,"final","kit","P4",status="confirmed" if di%2 else "void")])
        msg(7,ops=[notice(7)])
        msg(7,[approve(7,h)])
        msg(7,[cmd(7,"withdraw",3,"final","kit",ref=aa)])
        msg(7,ops=[relative(7,5,"badge_clerk",0,"invitational",1)])
        msg(7,ops=[notice(7)])
        msg(8,ops=[notice(8)]); msg(8,ops=[notice(8)])
        for s,p in REGISTER_PHASE.items():
            d.register[s] = {team:[p] for team in t[:2]}
        d.orders = {s:{team:[p] for team in t} for s,p in ((4,"qualifier"),(5,"invitational"),(7,"final"))}
        d.orders[8] = {team:["qualifier","invitational"] for team in t}
        # Semantic command order is message order, including same-message order.
        by = {c.cmd_id:c for c in d.commands}
        d.commands = [by[x] for m in d.messages for x in m.commands]
        districts[d.desk] = d
    schedule = master_schedule()
    enrich(districts,schedule,seed)
    for d in districts.values():
        validate(d)
    validate_causality(districts,schedule)
    return districts,schedule


def validate_causality(districts,schedule):
    """Reject forward actual references and improperly ordered forensic halves."""
    phases={"qualifier":4,"invitational":5,"final":7}
    cases={}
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
    targets = {(c.team,c.field) for c in d.commands}
    for m in d.messages:
        for op in m.operations:
            if op["kind"] == "relative_actual":
                targets.add((op["team"],op["field"]))
            if op["kind"] == "emergency_recheck":
                targets.update((t,f) for t in d.roster for f in ("crate_tag","badge_clerk"))
    for m in d.messages:
        g = m.gossip_plan
        if g.get("category") == "aborted_draft_rumor" and (g["team"],g["field"]) in targets:
            raise ValueError("Aborted rumor overlaps a real season command")
