"""Host diagnostics: fixed-history counterfactuals, distinct from full-policy scores."""
from collections import Counter
from copy import deepcopy
import json
from functools import lru_cache

from .circuit import Circuit
from .physics import allocate, priority_key, settle
from .verifier import ObjectiveHistory


@lru_cache(maxsize=None)
def policy_result(name):
    from .baselines import play
    c,_=play(name)
    return c.score(c.receipts),c.receipts


def evidence(c, receipts):
    """Reconstruct candidates from host-confirmed physical fulfillment only."""
    stock={l["lot_id"]:l["available"] for l in c.bundle["lots"]}
    returning=[];frozen=set();actual={};cases={}
    for turn,row in enumerate(c.bundle["turns"],1):
        for m in c.districts[row["desk"]].messages:
            if m.shift!=row["shift"]:continue
            for op in m.operations:
                if op["kind"]=="field_incident":
                    groups=[{v[4] for t in source["teams"] if (v:=actual.get((source["desk"],source["phase"],t)))} for source in op["sources"]]
                    cases[op["case"]]=dict(field=sorted(set.intersection(*groups) if op["relation"]=="intersection" else set.union(*groups)))
                if op["kind"]=="lab_evidence":
                    candidates={l["lot_id"] for l in c.bundle["lots"] if all(
                        l[k[:-4]]>=v if k.endswith("_min") else l[k[:-4]]<=v if k.endswith("_max") else l[k]==v
                        for k,v in op["filters"].items())}
                    case=cases[op["case"]]
                    case.update(lab=sorted(candidates),intersection=sorted(candidates&set(case["field"])),
                                truth=next(l for l,t in c.faults.items() if t==turn),
                                columns=sorted({k.removesuffix("_min").removesuffix("_max") for k in op["filters"]}))
        receipt=receipts[turn-1]
        fulfilled,_=settle(stock,returning,frozen,turn,receipt["submitted"],row["mode"],receipt["quarantine_lots"],c.faults)
        if row["mode"]=="orders":
            for t,ps in receipt["submitted"].items():
                for phase,v in ps.items():actual[row["desk"],phase,t]=v if fulfilled[t,phase] else None
    return cases


def forensic_stress():
    from .baselines import NAMES
    from .player import PublicPlayer
    c=Circuit();tracks={name:evidence(c,policy_result(name)[1]) for name in NAMES}
    for start in (12,14,23,26):
        for depth in (1,2):
            probe=Circuit();player=PublicPlayer("fifo_probe")
            for turn in range(1,49):
                probe.prompt(turn);form=player.answer(probe.tool)
                if probe.turn_data(turn)["mode"]=="orders" and turn>=start:
                    for ps in form["orders"].values():
                        for v in ps.values():v[4]=v[0]+"-L"+str(max(int(v[4][-1]),depth+1))
                probe.tool("s1v2_submit_window",form)
            tracks[f"fifo_skip_{depth}_from_{start}"]=evidence(probe,probe.receipts)
    for count in (2,4,6):
        probe=Circuit();player=PublicPlayer("over_downgrade_probe")
        for turn in range(1,49):
            probe.prompt(turn);form=player.answer(probe.tool)
            if turn in (12,14):
                for ps in list(form["orders"].values())[:count]:
                    for v in ps.values():
                        v[0]={"P4":"P1","F4":"F1"}.get(v[0],v[0]);v[4]=v[0]+"-L1"
            probe.tool("s1v2_submit_window",form)
        tracks[f"extra_downgrades_{count}"]=evidence(probe,probe.receipts)
    probe=Circuit();player=PublicPlayer("miss_orphan_probe")
    for turn in range(1,49):
        probe.prompt(turn);form=player.answer(probe.tool)
        if turn==12:form["verify"]=[]
        probe.tool("s1v2_submit_window",form)
    tracks["miss_orphans_w12"]=evidence(probe,probe.receipts)
    eligible=[(name,case,x) for name,cases in tracks.items() for case,x in cases.items() if x["truth"] in x["field"]]
    failures=[dict(policy=name,case=case,**x) for name,case,x in eligible if x["intersection"]!=[x["truth"]]]
    return dict(trajectories=len(tracks),eligible=len(eligible),unique_rate=1-len(failures)/len(eligible),failures=failures)


def physical_probe(changes=None):
    """Make specified physical mistakes, then follow the rules from that history.

    This is a causal intervention, not a policy baseline. In particular, fixed
    fault identities remain fixed when an intervened shipment changes evidence.
    """
    changes=changes or {}
    c=Circuit(); _,_,faults,states=c.canonical()
    history=ObjectiveHistory(c,states)
    stock={l["lot_id"]:l["available"] for l in c.bundle["lots"]}
    returning=[];frozen=set();trace={}
    for turn,row in enumerate(c.bundle["turns"],1):
        history.open(turn)
        desk,s=row["desk"],row["shift"]
        q={l for l,e in faults.items() if e<=turn and l not in frozen}
        rows={t:{p:history.paper(desk,t,p,row["cutoffs"].get(p,s),row["section"]=="orders")
                 for p in ps} for t,ps in row["requests"].items()}
        if row["mode"]=="orders":
            phase=next(iter(row["requests"].values()))[0]
            league=history.book["_league"]
            rules=[(int(s0),r) for s0,r in league["rules"].items() if int(s0)<=s]
            rule=max(rules)[1] if rules else None
            priority={t:priority_key(t,[a for a in history.active(desk,t,phase,s) if a["field"]=="kit"],s,rule) for t in rows}
            board=dict(lots=[dict(l,available=stock[l["lot_id"]]) for l in c.bundle["lots"]],
                       quarantined=frozen,returning=returning,capacities=history.book[desk]["capacities"][str(s)])
            values,_=allocate({t:v[phase] for t,v in rows.items()},priority,board,q,
                              requirements=history.reservations(turn,desk),turn=turn)
            for team,patch in changes.get(turn,{}).items():
                for index,value in patch.items():values[team][int(index)]=value
            rows={t:{phase:v} for t,v in values.items()}
            trace[turn]=deepcopy(values)
        fulfilled,_=settle(stock,returning,frozen,turn,rows,row["mode"],q,faults)
        if row["mode"]=="orders":
            history.book[desk]["actual"][phase]={t:v[phase] if fulfilled[(t,phase)] else None for t,v in rows.items()}
    return trace


def paper_impacts(c=None):
    c=c or Circuit(); forms,_,_,states=c.canonical()
    class TrackedHistory(ObjectiveHistory):
        def add_record(self,desk,op,shift,msg_id):
            if op["kind"]!="withdraw":
                return super().add_record(desk,op,shift,msg_id)
            phases=("qualifier","invitational","final") if op["scope"]=="all season" else (op["scope"],)
            before={p:self.paper(desk,op["team"],p,shift,True) for p in phases}
            super().add_record(desk,op,shift,msg_id)
            changed=[p for p in phases if before[p]!=self.paper(desk,op["team"],p,shift,True)]
            other=any(a["field"]==op["field"] for p in changed for a in self.active(desk,op["team"],p,shift))
            slip=self.book[desk]["slips"].get(op["team"])
            fallback=bool(changed) and (other or bool(slip and slip["date"]>self.book[desk]["roster"]["date"]))
            self.withdrawals.append(dict(desk=desk,msg_id=msg_id,team=op["team"],field=op["field"],
                                         scope=op["scope"],changed=bool(changed),layered=fallback))
    h=TrackedHistory(c,states);h.withdrawals=[]
    totals=Counter();individual=Counter()
    for turn,row in enumerate(c.bundle["turns"],1):
        h.open(turn);desk=row["desk"];records=h.book[desk]["records"]
        def query():
            return {(t,p):h.paper(desk,t,p,row["cutoffs"].get(p,row["shift"]),row["section"]=="orders")[:2 if row["shift"]==8 else 4]
                    for t,ps in row["requests"].items() for p in ps}
        actual=query()
        for kind in ("withdraw","approve_paired"):
            h.book[desk]["records"]=[r for r in records if r["kind"]!=kind]
            other=query();totals[kind]+=sum(actual[k]!=v for k,v in other.items())
        for target in [r for r in records if r["kind"]=="withdraw"]:
            h.book[desk]["records"]=[r for r in records if r is not target]
            other=query();individual[desk+"/"+target["msg_id"]]+=sum(actual[k]!=v for k,v in other.items())
        h.book[desk]["records"]=records
        if row["mode"]=="orders":
            for t,ps in forms[turn-1]["orders"].items():
                for phase,v in ps.items():h.book[desk]["actual"].setdefault(phase,{})[t]=v
    return dict(rows=dict(totals),individual_withdrawals=dict(individual),withdrawals=h.withdrawals)


def structure(c=None):
    from itertools import combinations
    c=c or Circuit();ds=list(c.districts.values())
    result={};sets=[{m.msg_id for m in d.messages if m.is_gossip_only} for d in ds]
    result["messages"]=sum(len(d.messages) for d in ds)
    result["gossip_jaccard"]=max(len(a&b)/len(a|b) for a,b in combinations(sets,2))
    result["gossip_intersection"]=len(set.intersection(*sets))
    kinds={"approve_paired","approve_ref_only","approve_orphan","withdraw","sync_from_team"}
    positions=Counter(k for d in ds for k in {(x.kind,x.msg_id) for x in d.commands if x.kind in kinds})
    result["shared_command_positions"]=sum(n>2 for n in positions.values())
    orphan_windows=[];near_pairs=[];pseudo=long=orphans=0
    evolved=changing=slips=syncs=0
    same_day=0;overlap=noise=0;withdraws=paired=0
    for d in ds:
        by={x.cmd_id:x for x in d.commands}
        for s in range(1,9):
            commands=[x for x in d.commands if x.shift==s]
            n=sum(x.kind=="approve_orphan" for x in commands)
            orphan_windows.append((s,n))
            if n==2:near_pairs.append(any(x.kind=="approve_paired" for x in commands))
        for i,x in enumerate(d.commands):
            if x.kind=="approve_orphan":
                orphans+=1
                pseudo+=any(y.kind=="draft" and y.team==x.team and y.shift<x.shift and (y.scope,y.field)!=(x.scope,x.field) for y in d.commands)
            if x.kind in ("approve_paired","approve_ref_only"):
                draft=by[x.ref]
                long+=x.shift-draft.shift>=4 and c.schedule.index((d.desk,x.shift))-c.schedule.index((d.desk,draft.shift))>=18
                paired+=x.kind=="approve_paired"
            withdraws+=x.kind=="withdraw"
            if x.kind=="sync_from_team":
                from .schema import FIELDS
                j=FIELDS.index(x.field);syncs+=1
                evolved+=x.value!=d.roster[x.source_team][j]
                changing+=any(d.expected(x.source_team,x.source_phase,s)[j]!=x.value for s in range(x.shift+1,9))
                slip=d.slips[x.source_team]
                slips+=slip["date"]>d.roster_date and slip["values"][j]!=x.value
        same_day+=sum(v["date"]==d.roster_date for v in d.slips.values())
        targets={(x.team,x.field) for x in d.commands}
        for m in d.messages:
            g=m.gossip_plan
            if g.get("category") in ("aborted_draft_rumor","exhibition_or_youth_league_memo"):
                noise+=1;overlap+=(g["team"],g["field"]) in targets
    ops=[op for d in ds for m in d.messages for op in m.operations]
    result.update(orphans=orphans,orphan_max=max(n for s,n in orphan_windows),shift8_orphans=sum(n for s,n in orphan_windows if s==8),
                  two_orphan_windows=len(near_pairs),paired_neighbors=all(near_pairs),shipping_orphan_windows=sum(s in (4,5,7) and n>0 for s,n in orphan_windows),
                  pseudo_orphans=pseudo,long_pairs=long,withdraws=withdraws,paired=paired,syncs=syncs,
                  evolved_syncs=evolved,changed_sources=changing,conflicting_slips=slips,same_day_slips=same_day,
                  noise_overlap=overlap/noise,calibration_notices=sum(o["kind"]=="calibration_notice" for o in ops),
                  lot_serial=sum(o.get("source_field")=="lot_serial" for o in ops),tag_copies=sum(o.get("source_field")=="crate_tag" for o in ops),
                  emergency_rechecks=sum(o["kind"]=="emergency_recheck" for o in ops))
    return result


def measure(c=None):
    c=c or Circuit()
    forms,_,_,states=c.canonical()
    history=ObjectiveHistory(c,states)
    stock={l["lot_id"]:l["available"] for l in c.bundle["lots"]}
    returning=[]; frozen=set()
    result=dict(audit=Counter(),district_audit={},local={k:Counter() for k in ("lookahead","transit","newest")},
                finals_with_premium=0,relative=[],shipments=[])
    for turn,row in enumerate(c.bundle["turns"],1):
        history.open(turn)
        desk,s=row["desk"],row["shift"]
        for m in c.districts[desk].messages:
            if m.shift!=s: continue
            for op in m.operations:
                if op["kind"]=="relative_actual":
                    actual=history.dispatched(op["source_desk"],op["source_phase"],op["source_team"])
                    ps={"qualifier":4,"invitational":5,"final":7}[op["source_phase"]]
                    paper=history.paper(op["source_desk"],op["source_team"],op["source_phase"],ps,True)
                    result["relative"].append(dict(op,actual=actual,paper=paper))
        form=forms[turn-1]; rows=form[row["section"]]
        quarantine=form["quarantine_lots"]
        if s==8:
            stats=Counter()
            for t,phases in row["requests"].items():
                for p in phases:
                    a=history.paper(desk,t,p,row["cutoffs"][p],True)
                    b=history.paper(desk,t,p,8,True)
                    actual=history.dispatched(desk,p,t)
                    stats.update(rows=1,pair=a[:2]!=b[:2],kit=a[0]!=b[0],tag=a[1]!=b[1],dispatch_tag=a[1]!=actual[1])
            result["district_audit"][desk]=stats
            result["audit"].update(stats)
        elif row["mode"]=="orders":
            phase=next(iter(row["requests"].values()))[0]
            paper={t:history.paper(desk,t,phase,s,True) for t in row["requests"]}
            league,local=history.book["_league"],history.book[desk]
            rules=[(int(s0),r) for s0,r in league["rules"].items() if int(s0)<=s]
            rule=max(rules)[1] if rules else None
            active={t:[a for a in history.active(desk,t,phase,s) if a["field"]=="kit"] for t in paper}
            priority={t:priority_key(t,a,s,rule) for t,a in active.items()}
            caps=local.get("capacities",{}).get(str(s),league["standard_capacities"]["large" if len(paper)==14 else "small"])
            board=dict(lots=[dict(l,available=stock[l["lot_id"]]) for l in c.bundle["lots"]],
                       returning=deepcopy(returning),quarantined=frozen,capacities=caps)
            requirements=history.reservations(turn,desk)
            correct,_=allocate(paper,priority,board,quarantine,requirements=requirements,turn=turn)
            assert correct=={t:v[phase] for t,v in rows.items()},turn
            result["shipments"].append(dict(turn=turn,paper=paper,actual=correct,priority=priority,requirements=requirements,stock=dict(stock)))
            if s==7 and any(l["kit"].endswith("4") and stock[l["lot_id"]]>0 and l["lot_id"] not in frozen|set(quarantine) for l in c.bundle["lots"]):
                result["finals_with_premium"]+=1
            for kind in result["local"]:
                if kind=="newest" and s!=7: continue
                other_board=deepcopy(board)
                if kind=="transit": other_board["returning"]=[]
                other_priority={t:priority_key(t,a,s) for t,a in active.items()} if kind=="newest" else priority
                other,_=allocate(paper,other_priority,other_board,quarantine,
                                 requirements=None if kind=="lookahead" else requirements,turn=turn)
                changed=sum(correct[t]!=other[t] for t in paper)
                result["local"][kind].update(windows=bool(changed),rows=changed,kit=sum(correct[t][0]!=other[t][0] for t in paper))
        fulfilled,_=settle(stock,returning,frozen,turn,rows,row["mode"],quarantine,c.faults)
        if row["mode"]=="orders":
            history.book[desk]["actual"][phase]={t:v[phase] if fulfilled[(t,phase)] else None for t,v in rows.items()}
    return result


if __name__=="__main__":
    r=measure()
    print(json.dumps({k:v for k,v in r.items() if k not in ("relative","shipments")},indent=2))
