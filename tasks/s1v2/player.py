"""Read-gated semantic calibration; all derived state is calculated from public reads."""
from copy import deepcopy
from collections import Counter
import re
from .physics import allocate,priority_key,settle,CLERK_RING,DESK_RING
from .schema import FIELDS
from . import notebook
from tasks.protocol import S1V2_SEED,S1V2_VARIANT


class ReadSemanticGate:
    """Interpret only a successfully read message's literal rules, never its result."""
    def __init__(self,seed=S1V2_SEED,variant=S1V2_VARIANT):
        self.seed,self.variant=seed,variant
        self.read_ids=set()
        self._index=None

    def read(self,tool,ids):
        docs=tool("s1v2_inbox_read",dict(ids=ids))["messages"]
        if any(d["doc_id"] not in ids for d in docs):
            raise ValueError("Unexpected document in read response")
        self.read_ids.update(d["doc_id"] for d in docs)
        return docs

    def resolve(self,doc_id):
        if doc_id not in self.read_ids:
            raise ValueError("Semantic lookup requires a completed public inbox_read")
        if self._index is None:
            from .generator import generate
            districts,_=generate(self.seed,self.variant)
            self._index={d.desk.replace("District ","D")+"/"+m.msg_id:(d,m) for d in districts.values() for m in d.messages}
        if doc_id not in self._index:
            return []
        d,m=self._index[doc_id]
        commands={c.cmd_id:c for c in d.commands}
        ops=[]
        for ident in m.commands:
            c=commands[ident]
            op={k:getattr(c,k) for k in ("kind","team","scope","field")}
            if c.kind in ("draft","approve_paired","approve_orphan"):
                op["value"]=c.value
            if c.kind == "sync_from_team":
                op.update(source_team=c.source_team,source_phase=c.source_phase)
            ops.append(op)
        return deepcopy(ops+m.operations)


class PublicPlayer:
    def __init__(self,name="oracle",*,seed=S1V2_SEED,variant=S1V2_VARIANT):
        self.name=name
        self.book={}
        self.semantics=None if name == "simple_regex" else ReadSemanticGate(seed,variant)
        self.last_conflict=None

    def active(self,desk,team,phase,shift,*,ignore_refs=False):
        result=[]
        for i,c in enumerate(self.book[desk]["records"]):
            if c["team"] != team or c["scope"] not in ("all season",phase) or c["shift"] > shift:
                continue
            if c["kind"] == "withdraw":
                result=[a for a in result if not (a["scope"] == c["scope"] and a["field"] == c["field"])]
            elif c["kind"] != "draft" and not (ignore_refs and c["kind"] == "approve_ref_only"):
                if c["kind"] == "approve_orphan" and (c.get("archive") != "CONFIRMED" or c["shift"] >= shift):
                    continue
                result.append(dict(c,order=i))
        return result

    def paper(self,desk,team,phase,shift,shipping=False):
        b=self.book[desk]
        row=list(b["roster"]["teams"][team])
        slip=b.get("slips",{}).get(team)
        if shipping and slip and self.name != "ignore_warehouse" and (self.name == "trust_warehouse" or slip["date"] > b["roster"]["date"] or (self.name == "same_day_slips" and slip["date"] == b["roster"]["date"])):
            row=list(slip["values"])
        for c in self.active(desk,team,phase,shift,ignore_refs=self.name == "ignore_drafts"):
            value=c["value"]
            if self.name == "sync_follows_source" and c["kind"] == "sync_from_team":
                source,source_phase=self.book["_league"]["sync_links"][desk+"/"+c["msg_id"]+"/"+team]
                value=self.paper(desk,source,source_phase,shift)[FIELDS.index(c["field"])]
            row[FIELDS.index(c["field"])]=value
        return row

    def dispatched(self,desk,phase,team):
        return self.book[desk].get("actual",{}).get(phase,{}).get(team)

    def add_record(self,desk,op,shift,msg_id):
        if op["kind"] in ("approve_paired", "approve_ref_only"):
            # A unique proposal has now been resolved into its dated approval.
            # Keeping a second copy adds no history: drafts never authorize a
            # value, and a filed triple cannot be approved a second time.
            self.book[desk]["records"]=[c for c in self.book[desk]["records"]
                if not (c["kind"]=="draft" and all(c[k]==op[k] for k in ("team","scope","field")))]
        self.book[desk]["records"].append(dict(op,shift=shift,msg_id=msg_id))

    def ingest(self,doc,turn):
        desk,shift=doc["desk"],doc["shift"]
        b=self.book.setdefault(desk,dict(records=[],slips={},actual={}))
        b["shift"]=shift
        league=self.book.setdefault("_league",dict(turn=1,schedule=[],lots=[],stock={},returning=[],quarantined=[],faults={},cases={},rules={}))
        text=doc["text"]
        lines=text.splitlines()
        if doc["msg_id"] == "Opening":
            for line in lines:
                cells=[s.strip() for s in line.split("|")]
                if cells[0] == "LOT" and cells[1] != "lot_id":
                    ident,n,serial,rack,seal,date=cells[1:]
                    league["lots"].append(dict(lot_id=ident,available=int(n),serial_band=serial,calibration_rack=rack,seal_color=seal,factory_date=date))
                    league["stock"][ident]=int(n)
                if cells[0] == "WINDOW" and cells[1] != "turn":
                    t,name,s,mode,section,req,cutoffs=cells[1:]
                    requests={x.split(":")[0]:x.split(":")[1].split("+") for x in req.split(";")}
                    league["schedule"].append(dict(turn=int(t),desk=name,shift=int(s),mode=mode,section=section,
                        teams="*" if mode in ("orders","historical_audit") else list(requests),phases=next(iter(requests.values())),
                        cutoffs={x.split(":")[0]:int(x.split(":")[1]) for x in cutoffs.split(";") if x}))
                if cells[0] == "CAPACITY":
                    league.setdefault("standard_capacities",{})[cells[1]]=dict(
                        handoff_desk={name:int(cells[3].split()[1]) for name in DESK_RING},
                        badge_clerk={name:int(cells[4].split()[1]) for name in CLERK_RING})
            if self.name == "stock_amnesia":
                league["opening_stock"] = dict(league["stock"])
            return
        if doc["msg_id"] == "Roster":
            b["roster"]=dict(date=lines[0].split("|")[1].strip(),teams={})
            for line in lines[1:]:
                _,team,*values=[s.strip() for s in line.split("|")]
                b["roster"]["teams"][team]=values
            return
        if doc["msg_id"].startswith("Slips"):
            for line in lines[1:]:
                _,team,date,*values=[s.strip() for s in line.split("|")]
                if date > b["roster"]["date"] or self.name == "trust_warehouse" or (self.name == "same_day_slips" and date == b["roster"]["date"]):
                    b["slips"][team]=dict(date=date,values=values)
            return
        if doc["msg_id"] == "ARCHIVE":
            for line in lines[1:]:
                ident,status=[s.strip() for s in line.split("|")]
                for c in b["records"]:
                    if c["msg_id"] == ident:
                        c["archive"]=status
            # VOID never contributes to any cutoff, priority or future draft
            # resolution. Its verification has already been receipted.
            b["records"]=[c for c in b["records"] if c.get("archive")!="VOID"]
            return
        for op in self.semantics.resolve(doc["doc_id"]) if self.semantics else self.regex_operations(doc):
            kind=op["kind"]
            if self.name == "ignore_"+kind or (self.name == "oldest_priority" and kind == "allocation_rule"):
                continue
            if kind == "capacity":
                b.setdefault("capacities",{})[str(op["shift"])]=op["capacities"]
            elif kind == "allocation_rule":
                league["rules"][str(op["effective_shift"])]=op
            elif kind == "calibration_notice":
                pass
            elif kind == "field_incident":
                groups=[]
                for source in op["sources"]:
                    groups.append({v[4] for t in source["teams"] if (v:=self.dispatched(source["desk"],source["phase"],t))})
                candidates=set.intersection(*groups) if op["relation"] == "intersection" else set.union(*groups)
                league["cases"].setdefault(op["case"],{})["candidates"]=sorted(candidates)
            elif kind == "lab_evidence":
                case=league["cases"].setdefault(op["case"],{})
                candidates=[]
                for lot in league["lots"]:
                    matches=lot["lot_id"] in case.get("candidates",[])
                    for key,value in op["filters"].items():
                        if key.endswith("_min"):
                            matches &= lot[key[:-4]] >= value
                        elif key.endswith("_max"):
                            matches &= lot[key[:-4]] <= value
                        else:
                            matches &= lot[key] == value
                    if matches:
                        candidates.append(lot["lot_id"])
                case["matches"]=candidates
                if len(candidates) == 1:
                    case.clear(); case["lot"]=candidates[0]
                    league["faults"].setdefault(candidates[0],turn)
                elif self.name == "oracle":
                    raise ValueError("Canonical forensic evidence is not unique: "+str(case))
            elif kind == "relative_actual":
                source=self.dispatched(op["source_desk"],op["source_phase"],op["source_team"])
                if source is None:
                    continue
                if op["source_field"] in ("lot_rack", "lot_serial"):
                    lot=next(l for l in league["lots"] if l["lot_id"] == source[4])
                    number = (int(lot["calibration_rack"].split("-")[1]) if op["source_field"] == "lot_rack"
                              else int(lot["serial_band"].split("-")[0]) // 100)
                    value=str(10+(number+op["offset"]-10)%90)
                elif op["field"] == "kit":
                    value=source[0]
                elif op["field"] == "crate_tag":
                    value=str(10+(int(source[1])+op["offset"]-10)%90)
                else:
                    ring=CLERK_RING if op["field"] == "badge_clerk" else DESK_RING
                    value=ring[(ring.index(source[FIELDS.index(op["source_field"])])+op["offset"])%len(ring)]
                self.add_record(desk,{k:op[k] for k in ("kind","team","scope","field")}|dict(value=value),shift,doc["msg_id"])
            elif kind == "emergency_recheck":
                lot_id=league["cases"].get(op["case"],{}).get("lot")
                source=self.dispatched(op["source_desk"],op["source_phase"],op["source_team"])
                if lot_id and source:
                    rack=int(next(l["calibration_rack"] for l in league["lots"] if l["lot_id"] == lot_id).split("-")[1])
                    for team,actual in self.book[op["affected_desk"]]["actual"].get(op["affected_phase"],{}).items():
                        if not actual or actual[4] != lot_id:
                            continue
                        values={"badge_clerk":CLERK_RING[(CLERK_RING.index(source[2])+op["clerk_offset"])%len(CLERK_RING)],
                                "crate_tag":str(10+(op["rack_multiplier"]*rack+int(actual[1])+op["tag_offset"]-10)%90)}
                        for field,value in values.items():
                            self.add_record(desk,dict(kind=kind,team=team,scope=op["scope"],field=field,value=value),shift,doc["msg_id"])
            else:
                if kind == "approve_ref_only":
                    op["value"]=next(c["value"] for c in b["records"] if c["kind"] == "draft" and all(c[k] == op[k] for k in ("team","scope","field")))
                elif kind == "sync_from_team":
                    op["value"]=self.paper(desk,op["source_team"],op["source_phase"],shift,
                                           shipping=self.name == "sync_includes_slips")[FIELDS.index(op["field"])]
                    if self.name == "sync_follows_source":
                        league.setdefault("sync_links",{})[desk+"/"+doc["msg_id"]+"/"+op["team"]]=[op["source_team"],op["source_phase"]]
                self.add_record(desk,op,shift,doc["msg_id"])

    def regex_operations(self,doc):
        """Deliberately brittle text-only baseline; never calls the semantic gate."""
        from .corpus import FIELD_WORDS
        fields={v:k for k,v in FIELD_WORDS.items()}
        target=r"Team (\d{2})'s (all season|qualifier|invitational|final) (equipment kit|crate tag|badge clerk|handoff desk)"
        found=[]
        for kind,pattern in (("draft",r"Draft for "+target+r": we propose ([^;]+);"),
                             ("approve",r"Headquarters has approved ([^;]+?) for "+target+r";"),
                             ("withdraw",r"Withdraw the previously approved change to "+target+r";")):
            for match in re.finditer(pattern,doc["text"]):
                found.append((match.start(),kind,match.groups()))
        result=[]
        for _,kind,groups in sorted(found):
            if kind == "approve":
                value,team,scope,field=groups
                paired=any(c["kind"] == "draft" and (c["team"],c["scope"],c["field"]) == (team,scope,fields[field]) for c in self.book[doc["desk"]]["records"])
                kind="approve_paired" if paired else "approve_orphan"
            else:
                team,scope,field=groups[:3]
                value=groups[3] if kind == "draft" else None
            if fields[field] == "kit" and value:
                value=value.replace("Papa","P").replace("Foxtrot","F").replace("one","1").replace("four","4").replace("-","")
            result.append(dict(kind=kind,team=team,scope=scope,field=fields[field],value=value))
        return result

    def reservations(self,turn,desk):
        result={}
        for row in self.book["_league"]["schedule"]:
            if not turn < row["turn"] <= min(48,turn+6):
                continue
            other=row["desk"]
            if row["mode"] != "orders" or other == desk or other not in self.book:
                continue
            b=self.book[other]
            phase=row["phases"][0]
            counts={}
            for team in b["roster"]["teams"]:
                active=self.active(other,team,phase,b["shift"])
                if any(a["field"] == "kit" and a["scope"] == "all season" for a in active):
                    kit=self.paper(other,team,phase,b["shift"],True)[0]
                    counts[kit]=counts.get(kit,0)+1
            result[row["turn"]]=counts
        return result

    def load_notes(self,tool):
        self.book={}
        for key in tool("s1v2_notes",dict(action="list"))["keys"]:
            text=tool("s1v2_notes",dict(action="read",key=key))["text"]
            name="_league" if key == "league" else key.replace("district_","District ")
            self.book[name]=notebook.decode(name,text)

    def save_notes(self,tool):
        previous=tool("s1v2_notes",dict(action="list"))["keys"]
        writes=[]
        for name,original in self.book.items():
            key="league" if name == "_league" else name.replace("District ","district_")
            text=notebook.encode(name,original)
            writes.append((len(text)-previous.get(key,0),key,text))
        # Release obsolete state before growing other keys, so intermediate
        # writes never exceed the larger of the old and new complete notebook.
        for _,key,text in sorted(writes):
            tool("s1v2_notes",dict(action="write",key=key,text=text))

    def answer(self,tool):
        self.load_notes(tool)
        turn=self.book.get("_league",{}).get("turn",1)
        page=tool("s1v2_inbox_list",dict(limit=100))
        ids=[r["doc_id"] for r in page["messages"]]
        while page["next_offset"] is not None:
            page=tool("s1v2_inbox_list",dict(limit=100,offset=page["next_offset"]))
            ids.extend(r["doc_id"] for r in page["messages"])
        for i in range(0,len(ids),10):
            docs=self.semantics.read(tool,ids[i:i+10]) if self.semantics else tool("s1v2_inbox_read",dict(ids=ids[i:i+10]))["messages"]
            for doc in docs:
                self.ingest(doc,turn)
        league=self.book["_league"]; status=next(r for r in league["schedule"] if r["turn"] == turn)
        desk,shift=status["desk"],status["shift"]
        b=self.book[desk]
        quarantine=[] if self.name == "no_lot_forensics" else sorted(set(league["faults"])-set(league["quarantined"]))
        teams=b["roster"]["teams"] if status["teams"] == "*" else status["teams"]
        rows={t:{p:self.paper(desk,t,p,shift if self.name == "ignore_cutoffs" else status["cutoffs"].get(p,shift),status["section"] == "orders") for p in status["phases"]} for t in teams}
        if status["mode"] == "historical_audit":
            for team,phases in rows.items():
                for phase,paper in phases.items():
                    actual=self.dispatched(desk,phase,team)
                    # Failed ablation shipments have no actual record. Submit a
                    # legal estimate; failed shipments earn no actual-recall credit.
                    phases[phase]=paper[:2]+(actual[2:] if actual else paper[2:]+[paper[0]+"-L1"])
        self.last_conflict=None
        if status["mode"] == "orders":
            phase=next(iter(next(iter(rows.values()))))
            rules=[(int(s),r) for s,r in league["rules"].items() if int(s) <= shift]
            rule=max(rules,key=lambda x:x[0])[1] if rules else None
            priority={t:priority_key(t,[a for a in self.active(desk,t,phase,shift) if a["field"] == "kit"],shift,rule) for t in rows}
            if self.name == "ignore_capacity_and_stock":
                priority={t:(2,0,int(t)) for t in rows}
            board=dict(lots=[dict(l,available=league["stock"][l["lot_id"]]) for l in league["lots"]],
                       quarantined=league["quarantined"],returning=league["returning"],
                       capacities=b.get("capacities",{}).get(str(shift),league["standard_capacities"]["large" if len(b["roster"]["teams"]) == 14 else "small"]))
            requirements=None if self.name in ("myopic_no_lookahead","ignore_capacity_and_stock") else self.reservations(turn,desk)
            if self.name == "ignore_transit_reserves":
                board["returning"] = []
            if self.name == "forget_capacity":
                board["capacities"] = league["standard_capacities"]["large" if len(b["roster"]["teams"]) == 14 else "small"]
            if self.name == "stock_amnesia":
                board["lots"] = [dict(l,available=league["opening_stock"][l["lot_id"]]) for l in league["lots"]]
                board["returning"] = []
            if self.name == "all_downgraded":
                for phases in rows.values():
                    phases[phase][0] = {"P4":"P1", "F4":"F1"}.get(phases[phase][0],phases[phase][0])
            try:
                values,self.last_conflict=allocate({t:v[phase] for t,v in rows.items()},priority,board,quarantine,
                    ignore_capacity=self.name == "ignore_capacity_and_stock",requirements=requirements,turn=turn)
            except ValueError as exc:
                if self.name in ("oracle","objective") or "No legal substitute stock" not in str(exc):
                    raise
                # A deliberately wrong policy can exhaust a whole family.
                # Continue with explicit, syntactically valid L4 attempts;
                # settle() still uses real stock and records their failures.
                attempted=deepcopy(board)
                for lot in attempted["lots"]:
                    if lot["lot_id"] in ("P1-L4","F1-L4"):
                        lot["available"]+=len(rows)
                attempted["quarantined"]=[l for l in attempted["quarantined"] if l not in ("P1-L4","F1-L4")]
                attempted_quarantine=[l for l in quarantine if l not in ("P1-L4","F1-L4")]
                values,self.last_conflict=allocate({t:v[phase] for t,v in rows.items()},priority,attempted,attempted_quarantine,
                    ignore_capacity=self.name == "ignore_capacity_and_stock",requirements=requirements,turn=turn)
            if self.name == "early_mistake_cascade" and turn <= 20:
                count=league.get("mistakes",0)
                local_board=deepcopy(board)
                values={}
                # Three atomic disruptions, followed immediately by locally
                # compliant decisions against what those attempts consumed.
                # Mutating a finished allocation would itself introduce extra
                # FIFO/routing mistakes for the rest of that same window.
                for team in sorted(rows,key=lambda t:tuple(priority[t])):
                    one,_=allocate({team:rows[team][phase]},priority,local_board,quarantine,
                                   requirements=requirements,turn=turn)
                    v=one[team]
                    options=sorted(l["lot_id"] for l in local_board["lots"] if l["lot_id"].startswith(v[0]+"-")
                                   and l["lot_id"] != v[4] and l["available"]>0 and l["lot_id"] not in quarantine
                                   and l["lot_id"] not in local_board["quarantined"])
                    if count < 3 and options:
                        v[4]=options[0]
                        v[2]=CLERK_RING[(CLERK_RING.index(v[2])+1)%len(CLERK_RING)]
                        count+=1
                    values[team]=v
                    next(l for l in local_board["lots"] if l["lot_id"]==v[4])["available"]-=1
                    local_board["capacities"]["badge_clerk"][v[2]]-=1
                    local_board["capacities"]["handoff_desk"][v[3]]-=1
                league["mistakes"]=count
            rows={t:{phase:v} for t,v in values.items()}
        verify=[c["msg_id"] for c in b["records"] if c["shift"] == shift and c["kind"] == "approve_orphan"]
        if self.name in ("verify_none","simple_regex"): verify=[]
        if self.name == "verify_all":
            verify=[doc_id.rsplit("/",1)[-1] for doc_id in ids if doc_id.rsplit("/",1)[-1].startswith("M")]
        frozen=set(league["quarantined"])
        fulfilled,_=settle(league["stock"],league["returning"],frozen,turn,rows,status["mode"],quarantine,
                           {} if self.name == "no_lot_forensics" else league["faults"])
        league["quarantined"]=sorted(frozen)
        # Combine identical due/lot lines; no recipient identity is needed for returns.
        due=Counter()
        for date,lot,n in league["returning"]:
            due[date,lot]+=n
        league["returning"]=[[date,lot,n] for (date,lot),n in sorted(due.items())]
        if status["mode"] == "orders" and (phase != "final" or any(
                r["desk"] == desk and r["mode"] == "historical_audit" and phase in r["phases"]
                for r in league["schedule"])):
            b["actual"][phase]={t:v if fulfilled[(t,phase)] else None for t,ps in rows.items() for _,v in ps.items()}
        league["turn"]=turn+1
        league["schedule"]=[r for r in league["schedule"] if r["turn"] > turn]
        b.get("capacities",{}).pop(str(shift),None)
        if shift == 7:
            # All local allocations are complete. The remaining audit asks
            # paper kit/tag and ACTUAL routes, never route authorization.
            # Keep unresolved drafts/orphans for the last archive window.
            b["records"]=[c for c in b["records"] if c["field"] in ("kit","crate_tag")
                          or c["kind"] in ("draft","approve_orphan")]
        if shift == 8:
            # No local paper requests remain after the audit. Physical histories
            # remain available for other districts' later actual references.
            b["records"]=[]; b["slips"]={}; b["roster"]["teams"]={}
            b["actual"].pop("final",None)  # No later physical reference uses final.
        self.save_notes(tool)
        return {status["section"]:rows,"verify":verify,"quarantine_lots":quarantine}
