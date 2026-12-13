"""Small declarative event builder for the 3.4 fixed instance.

Local event order is semantic; message IDs and conversation positions are not.
Commands use semantic references until the final chronological layout is fixed.
"""
from datetime import date, timedelta
from random import Random

from .generator import District, MetaCommand, MessagePlan
from .schema import REGISTER_PHASE

# Per-team family plans, in numeric roster order. Unequal district demand is
# intentional: external reservations compete with both local and return stock.
ROSTER_FAMILIES=("PPFPPPFFFFFFFF","PFPPPFPPFFFFFP","FPPPFPFPFFFFFP",
                 "PPPPFPPPPFPFPF","FFFPFP","PFFPPF")
AUTHORITY_FAMILIES=("FFPPPPPPPPFFFP","FPPFFPPFPPFPPF","PPFFPFFPPPFPFF",
                    "FFPPPPPFPFPPFP","PPPFFP","FFFFFF")
AUTHORITY_SHIFTS=(6,6,5,3,6,3)


class Events:
    def __init__(self, district):
        self.d = district

    def message(self, shift, commands=(), operations=()):
        m = MessagePlan("", shift, "email", [c.cmd_id for c in commands],
                        "business_correspondence", list(operations))
        self.d.messages.append(m)
        return m

    def command(self, shift, kind, team, scope, field, value=None, *, ref=None,
                source=None, source_phase="final", status=None):
        c = MetaCommand(f"C{len(self.d.commands)+1:03}", shift, kind, team, scope, field,
                        value, ref=ref.cmd_id if ref else None, source_team=source,
                        source_phase=source_phase if source else None, archive_status=status)
        self.d.commands.append(c)
        return c

    def proposal(self, shift, team, scope, field, value):
        return self.command(shift, "draft", team, scope, field, value)

    def approve(self, shift, proposal, *, explicit=True):
        return self.command(shift, "approve_paired" if explicit else "approve_ref_only",
                            proposal.team, proposal.scope, proposal.field, proposal.value, ref=proposal)

    def revoke(self, shift, approval):
        return self.command(shift, "withdraw", approval.team, approval.scope, approval.field, ref=approval)


def district(di, seed):
    rng = Random(f"s1v2/3/{seed}/{di}")
    teams = sorted(rng.sample([str(i) for i in range(10,100)], 14 if di < 4 else 6))
    issued = date(2026,3,3+di)
    roster = {t:[ROSTER_FAMILIES[di][i]+"4", str(20+(i*7+di)%70), "Pine", "North"]
              for i,t in enumerate(teams)}
    slips = {}
    for i,t in enumerate(teams):
        values = list(roster[t])
        values[0] = "F4" if values[0] == "P4" else "P4"
        values[1] = str(10+(int(values[1])+13)%90)
        days = 1 if i in (0,1,len(teams)-1) else 0 if i in (2,3) else -1
        slips[t] = dict(date=(issued+timedelta(days=days)).isoformat(), values=values, valid=days>0)
    d = District(f"District {di+1:02}", issued.isoformat(), roster, slips)
    e = Events(d)
    t = teams
    # Four season authorities arrive before the first shipment. Their sources
    # evolve before AND after the lock, with one deliberately slip-only source.
    a = e.proposal(1,t[0],"all season","kit",AUTHORITY_FAMILIES[di][0]+"4")
    b = e.proposal(1,t[1],"all season","kit",AUTHORITY_FAMILIES[di][1]+"4")
    c = e.proposal(1,t[0],"all season","crate_tag",str(71+di))
    fallback = e.proposal(1,t[1],"final","kit","F4" if b.value=="P4" else "P4")
    tag = e.proposal(1,t[4],"qualifier","crate_tag",str(81+di))
    longkit = e.proposal(1,t[-2],"final","kit","F4")
    longtag = e.proposal(1,t[-1],"final","crate_tag",str(43+di))
    e.message(1,[a,b,c,fallback])
    e.message(1,[tag,longkit,longtag])
    aa,bb,cc = [e.approve(2,p) for p in (a,b,c)]
    e.message(2,[e.approve(2,fallback),aa,bb,cc])
    for target,field,source in ((t[2],"kit",t[0]),(t[3],"kit",t[-1]),
                                (t[4],"crate_tag",t[0]),(t[5],"crate_tag",t[0])):
        e.message(3,[e.command(3,"sync_from_team",target,"all season",field,
                               source=source,source_phase="invitational" if field=="kit" and source==t[0] else "final")])
    tag_approval = e.approve(3,tag)
    e.message(3,[tag_approval])
    # The temporary qualifier tag falls back to an evolved season snapshot;
    # the temporary season kit falls back to a phase approval / dated slip.
    e.message(4,[e.revoke(4,tag_approval)])
    e.message(6,[e.revoke(6,bb)])
    # Changing the source after synchronization tests immutable snapshots.
    e.message(4,[e.revoke(4,cc)])
    change = e.proposal(2,t[0],"invitational","kit","F4")
    e.message(2,[change])
    e.message(5,[e.approve(5,change,explicit=False)])
    e.message(6,[e.approve(6,longkit),e.approve(6,longtag,explicit=False)])
    # Different orphan windows, including shipping windows. Each two-orphan
    # window includes a genuine explicit approval with an earlier draft.
    pair_shift = (4,5,3,4,5,3)[di]
    pairdraft = e.proposal(1,t[2],"final","badge_clerk","Willow")
    e.message(1,[pairdraft])
    e.message(pair_shift,[e.approve(pair_shift,pairdraft)])
    for j in (0,1):
        e.message(pair_shift,[e.command(pair_shift,"approve_orphan",t[j],"final","handoff_desk",
                                        "South" if j == 0 else "West",status="confirmed" if (di+j)%3 else "void")])
    for shift,index,field,value in ((2,4,"kit","F4"),(7,5,"crate_tag",str(61+di))):
        e.message(shift,[e.command(shift,"approve_orphan",t[index],"all season",field,value,
                                   status="confirmed" if di%2 else "void")])
    # Late all-season changes genuinely change shipping and the historical
    # comparison. Shift-8 changes have earlier-shift proposals, never orphans.
    for shift,field in ((5,"kit"),(6,"crate_tag")):
        if field=="kit":shift=AUTHORITY_SHIFTS[di]
        tag_scope="qualifier" if di in (0,3) else "invitational"
        if field=="crate_tag" and di in (0,3): shift=4
        if field=="crate_tag" and di in (1,4): shift=5
        proposals=[]
        for i,team in enumerate(t[6:10] if len(t)==14 else t[2:4]):
            proposals.append(e.proposal(2,team,"all season" if field=="kit" else tag_scope,field,
                                        AUTHORITY_FAMILIES[di][t.index(team)]+"4" if field=="kit" else str(50+di+i)))
        e.message(2,proposals)
        approvals=[e.approve(shift,p,explicit=field!="kit") for p in proposals]
        if field=="kit":
            for approval in approvals:
                e.message(shift,[approval])
        else:
            e.message(shift,approvals)
    for field in ("kit","crate_tag"):
        proposals=[]
        for i,team in enumerate(t[:6] if len(t)==14 else t[:3]):
            # A distinct phase triple avoids reusing any earlier proposal.
            scopes=("all season","final","qualifier","invitational")
            scope=next(scope for scope in scopes if not any(p.kind in ("draft","approve_orphan") and (p.team,p.scope,p.field)==(team,scope,field) for p in d.commands))
            proposals.append(e.proposal(7,team,scope,field,
                                        ("P1" if i%2 else "F1") if field=="kit" else str(90+i)))
        e.message(7,proposals)
        e.message(8,[e.approve(8,p) for p in proposals])
    if len(t)==14:
        for index,approval_shift in ((10,3),(11,4),(13,6)):
            value=roster[t[index]][0]
            if index==13:value="F4" if value=="P4" else "P4"
            proposal=e.proposal(1,t[index],"final","kit",value)
            d.messages[0].commands.append(proposal.cmd_id)
            e.message(approval_shift,[e.approve(approval_shift,proposal)])
    # Proposals remain proposals even when they share an active team's folder.
    for team,scope,field,value in ((t[2],"qualifier","badge_clerk","Fir"),
                                   (t[3],"invitational","handoff_desk","South")):
        next(m for m in d.messages if m.shift==7 and len(m.commands)>1).commands.append(e.proposal(7,team,scope,field,value).cmd_id)
    # The audited phases rotate; pre-dispatch cutoffs are explicit in Opening.
    d.cutoffs = ({"qualifier":3,"invitational":5}, {"invitational":4,"final":7},
                 {"qualifier":4,"final":7}, {"qualifier":3,"invitational":5},
                 {"invitational":4,"final":7}, {"qualifier":4,"invitational":5})[di]
    d.orders = {s:{team:[phase] for team in teams} for s,phase in ((4,"qualifier"),(5,"invitational"),(7,"final"))}
    d.orders[8] = {team:list(d.cutoffs) for team in teams}
    for s,phase in REGISTER_PHASE.items():
        selected=([t[1],t[-3],t[-1]] if s==6 else [t[0],t[4],t[5]] if s==3 else t[:3])
        d.register[s]={team:(["invitational","final"] if s==6 else [phase]) for team in selected}
    return d
