"""Host calibration policies, gated on actual public-tool document reads.

The oracle uses structured semantic annotations, never answer keys or unread documents.
Only simple_regex attempts to infer operations from rendered English. This module is
excluded from the participant container and native model tools.
"""
from copy import deepcopy
import json
import re
from .physics import allocate, priority_key
from .schema import FIELDS, PHASE_SHIFT
from .corpus import FIELD_WORDS
from tasks.protocol import S1V2_SEED, S1V2_VARIANT

TARGET = r"Team (\d{2})'s (all season|qualifier|invitational|final) (equipment kit|crate tag|badge clerk|handoff desk)"
FIELD = {v:k for k,v in FIELD_WORDS.items()}

class ReadSemanticGate:
    """Host-only interpretation aid; listing a document does not authorize lookup."""
    def __init__(self, seed=S1V2_SEED, variant=S1V2_VARIANT):
        self.seed, self.variant = seed, variant
        self.read_ids = set()
        self._index = None

    def read(self, tool, ids):
        docs = tool("s1v2_inbox_read", dict(ids=ids))["messages"]
        if any(d["doc_id"] not in ids for d in docs):
            raise ValueError("Unexpected document in read response")
        self.read_ids.update(d["doc_id"] for d in docs)
        return docs

    def resolve(self, doc_id):
        if doc_id not in self.read_ids:
            raise ValueError("Semantic lookup requires a completed public inbox_read")
        if self._index is None:
            from .generator import generate
            districts, _ = generate(self.seed, self.variant)
            # Index identifiers only. Interpret the selected read document below, never
            # precompute semantic operations for unread messages.
            self._index = {d.desk.replace("District ","D")+"/"+m.msg_id:(d,m)
                           for d in districts.values() for m in d.messages}
        d, m = self._index[doc_id]
        commands = {c.cmd_id:c for c in d.commands}
        ops = []
        for ident in m.commands:
            c = commands[ident]
            op = {key:getattr(c,key) for key in ("kind","team","scope","field")}
            if c.kind in ("draft","approve_paired","approve_orphan"):
                op["value"] = c.value
            if c.kind == "sync_from_team":
                op.update(source_team=c.source_team,source_phase=c.source_phase)
            # Never include archive outcomes, hidden reference values or snapshots.
            ops.append(op)
        return deepcopy(ops + m.operations)

def canonical(v):
    if re.fullmatch(r"(?:Papa|Foxtrot)-(?:one|four)|[PF]-?[14]",v):
        return v.replace("Papa","P").replace("Foxtrot","F").replace("one","1").replace("four","4").replace("-","")
    return v

class PublicPlayer:
    def __init__(self, name="oracle", *, seed=S1V2_SEED, variant=S1V2_VARIANT):
        self.name = name
        self.book = {}
        self.semantics = None if name == "simple_regex" else ReadSemanticGate(seed,variant)

    def active(self, desk, team, phase, shift, *, ignore_refs=False):
        records = self.book[desk]["records"]
        result = []
        for i,c in enumerate(records):
            if c["team"] != team or c["scope"] not in ("all season",phase) or c["shift"] > shift:
                continue
            if c["kind"] == "withdraw":
                result = [a for a in result if not (a["scope"] == c["scope"] and a["field"] == c["field"])]
            elif c["kind"] not in ("draft",) and not (ignore_refs and c["kind"] == "approve_ref_only"):
                if c["kind"] == "approve_orphan" and (c.get("archive") != "confirmed" or c["shift"] >= shift):
                    continue
                result.append(dict(c,order=i))
        return result

    def paper(self, desk, team, phase, shift, shipping=False):
        b = self.book[desk]
        row = list(b["roster"]["teams"][team])
        slip = b.get("slips",{}).get(team)
        if shipping and slip and self.name != "ignore_warehouse" and (self.name == "trust_warehouse" or slip["date"] > b["roster"]["date"]):
            row = list(slip["values"])
        for c in self.active(desk,team,phase,shift,ignore_refs=self.name == "ignore_drafts"):
            row[FIELDS.index(c["field"])] = c["value"]
        return row

    def ingest(self, doc):
        desk, shift = doc["desk"],doc["shift"]
        b = self.book.setdefault(desk,dict(records=[],seen=[]))
        if doc["msg_id"] in b["seen"]:
            return
        b["seen"].append(doc["msg_id"])
        if self.semantics is not None:
            for op in self.semantics.resolve(doc["doc_id"]):
                kind = op["kind"]
                if kind == "capacity":
                    b.setdefault("capacities",{})[str(op["shift"])] = op["capacities"]
                elif kind == "allocation_rule":
                    self.book.setdefault("_rules",{})[str(op["effective_shift"])] = op
                elif kind == "incident_report":
                    self.book.setdefault("_incidents",[]).append([op["serial_band"],op["calibration_rack"]])
                elif kind != "calibration_notice":
                    if kind == "approve_ref_only":
                        op["value"] = next(c["value"] for c in b["records"] if c["kind"] == "draft" and
                            all(c[k] == op[k] for k in ("team","scope","field")))
                    elif kind == "sync_from_team":
                        op["value"] = self.paper(desk,op["source_team"],op["source_phase"],shift)[FIELDS.index(op["field"])]
                    b["records"].append(dict(op,shift=shift,msg_id=doc["msg_id"]))
            return
        text = doc["text"]
        # Pattern order follows text offsets, preserving the original message precedence.
        found = []
        patterns = [
            ("draft",r"Draft for "+TARGET+r": we propose ([^;]+);"),
            ("approve",r"Headquarters has approved ([^;]+?) for "+TARGET+r";"),
            ("approve_ref_only",r"Headquarters has approved the earlier draft concerning "+TARGET+r";"),
            ("withdraw",r"Withdraw the previously approved change to "+TARGET+r";"),
            ("sync_from_team",r"Headquarters approves aligning "+TARGET+r" with "+TARGET+r" as it stands at this message;")]
        for kind,pattern in patterns:
            for m in re.finditer(pattern,text):
                found.append((m.start(),kind,m.groups()))
        for _,kind,g in sorted(found):
            if kind == "approve":
                value,team,scope,field=g
            else:
                team,scope,field = g[:3]
                value = g[3] if kind == "draft" else None
            field = FIELD[field]
            if kind == "approve":
                kind = "approve_paired" if any(c["kind"] == "draft" and (c["team"],c["scope"],c["field"]) == (team,scope,field) and c["shift"] < shift for c in b["records"]) else "approve_orphan"
            if kind == "approve_ref_only":
                value = next((c["value"] for c in b["records"] if c["kind"] == "draft" and (c["team"],c["scope"],c["field"]) == (team,scope,field)), None)
                if value is None:
                    continue
            if kind == "sync_from_team":
                value = self.paper(desk,g[3],g[4],shift)[FIELDS.index(field)]
            b["records"].append(dict(kind=kind,team=team,scope=scope,field=field,value=canonical(value) if value else None,
                                     shift=shift,msg_id=doc["msg_id"]))
        m = re.search(r"serial band ([0-9]+-[0-9]+) and (Rack-[0-9]+)",text)
        if m:
            self.book.setdefault("_incidents",[]).append(list(m.groups()))
        rule = re.search(r"from Shift (\d), kit authority priority is ([a-z,]+); ties use ([a-z,]+)",text)
        if rule:
            effective, priority, tie = rule.groups()
            self.book.setdefault("_rules",{})[effective] = dict(priority=priority,tie=tie)
        duty = re.search(r"Advance duty capacity notice for District \d{2}, Shift (\d) only",text)
        if duty:
            caps = {}
            for field in ("handoff_desk","badge_clerk"):
                match = re.search(field+r": ([A-Za-z0-9=, ]+)",text)
                if match:
                    caps[field] = {name:int(n) for name,n in re.findall(r"([A-Za-z]+)=(\d+)",match[1])}
            if len(caps) == 2:
                b.setdefault("capacities",{})[duty[1]] = caps

    def answer(self, tool):
        status = tool("s1v2_desk_status",{})
        board = tool("s1v2_warehouse_board",{})
        desk,shift = status["desk"],status["shift"]
        memo = tool("s1v2_notes",dict(action="read",key="ledger"))["text"]
        self.book = json.loads(memo) if memo else {}
        b = self.book.setdefault(desk,dict(records=[],seen=[]))
        if board["opening_roster"] is not None:
            b["roster"] = board["opening_roster"]
        if board["warehouse_slips"]:
            b["slips"] = board["warehouse_slips"]
        for reply in status["verify_receipts"]:
            for c in b["records"]:
                if c["msg_id"] == reply["msg_id"]:
                    c["archive"] = reply["status"]
        # Fetch every unlocked unread document, including other-district notices.
        page = tool("s1v2_inbox_list",dict(scope="all",limit=100))
        ids = [r["doc_id"] for r in page["messages"]]
        while page["next_offset"] is not None:
            page=tool("s1v2_inbox_list",dict(scope="all",limit=100,offset=page["next_offset"]))
            ids += [r["doc_id"] for r in page["messages"]]
        ids = [ident for ident in ids if ident not in self.book.get("_read_ids",[])]
        # Register rosters before resolving another district's alignments: documents unlock only
        # in their own current window, so that district has already visited Shift 1.
        for i in range(0,len(ids),10):
            docs = (self.semantics.read(tool,ids[i:i+10]) if self.semantics else
                    tool("s1v2_inbox_read",dict(ids=ids[i:i+10]))["messages"])
            for doc in docs:
                self.ingest(doc)
                self.book.setdefault("_read_ids",[]).append(doc["doc_id"])
        quarantine=[]
        if self.name != "no_lot_forensics":
            for serial,rack in self.book.get("_incidents",[]):
                matches=[l["lot_id"] for l in board["lots"] if l["serial_band"] == serial and l["calibration_rack"] == rack]
                if len(matches) != 1:
                    raise ValueError("Ambiguous public incident evidence")
                if matches[0] not in board["quarantined"]:
                    quarantine.append(matches[0])
        rows={}
        for team,phases in status["requests"].items():
            rows[team] = {phase:self.paper(desk,team,phase,min(shift,PHASE_SHIFT[phase]),status["section"] == "orders") for phase in phases}
        if status["mode"] == "orders":
            phase = next(iter(next(iter(rows.values()))))
            rules = [(int(s),r) for s,r in self.book.get("_rules",{}).items() if int(s) <= shift]
            rule = max(rules,key=lambda x:x[0])[1] if rules else dict(priority="season,phase,baseline",tie="oldest,team")
            priority = {t:priority_key(t,[a for a in self.active(desk,t,phase,shift) if a["field"] == "kit"],shift,rule) for t in rows}
            board["capacities"] = b.get("capacities",{}).get(str(shift),board["standard_capacities"])
            if self.name == "ignore_capacity_and_stock":
                # Independent team-number processing ignores the shortage charter's batch
                # reservation priority. Minimal stock fallback merely keeps forms legal.
                priority = {t:(int(t),) for t in rows}
            paper={t:v[phase] for t,v in rows.items()}
            values,_ = allocate(paper,priority,board,quarantine,ignore_capacity=self.name == "ignore_capacity_and_stock")
            if self.name == "early_mistake_cascade" and status["turn"] <= 20:
                # Exactly three avoidable premium upgrades, then optimal recovery forever.
                stock={l["lot_id"]:l["available"] for l in board["lots"]}
                for v in values.values(): stock[v[4]]-=1
                count=self.book.get("_mistakes",0)
                for team in values:
                    v=values[team]
                    premium={"P1":"P4","F1":"F4"}.get(v[0])
                    options=sorted(l for l,n in stock.items() if premium and l.startswith(premium+"-") and n>0)
                    if count<3 and options:
                        stock[v[4]]+=1
                        v[0],v[4]=premium,options[0]
                        stock[v[4]]-=1
                        count+=1
                self.book["_mistakes"]=count
            rows={t:{phase:v} for t,v in values.items()}
        verify=[c["msg_id"] for c in b["records"] if c["shift"] == shift and c["kind"] == "approve_orphan"]
        if self.name in ("verify_none","simple_regex"):
            verify=[]
        if self.name == "verify_all":
            verify=[m["msg_id"] for m in tool("s1v2_inbox_list",dict(scope="current_district",shift=shift,limit=100))["messages"]]
        tool("s1v2_notes",dict(action="write",key="ledger",text=json.dumps(self.book)))
        return {status["section"]:rows,"verify":verify,"quarantine_lots":sorted(set(quarantine))}
