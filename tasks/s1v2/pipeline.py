"""Host translation shards, physically redacted blind review, rewrites and freezing."""
import argparse
from dataclasses import asdict
from copy import deepcopy
import json
from pathlib import Path
import re
from tasks.protocol import S1V2_MATERIAL,S1V2_SCORING
from . import corpus
from .circuit import Circuit
from .generator import generate
from .schema import DOMAINS,FIELDS,RULES
from .scenario import MYSTERY_ARCS,NPCS
from .extraction_schema import SCHEMA,TEAM_KINDS,validate
from .tools import SPECS

PARTS = ("part_a","part_b","part_c","part_d")
PUBLIC_FIELDS = ("desk","shift","msg_id","channel","text")
BLIND_INSTRUCTIONS = """Read the supplied public English chronologically. Extract every actual atomic operation in order.
Personal conversation without a real business instruction yields operations: [] and reviewer_ambiguous_flag: false.
Do not infer instructions from speculation or personal stories. For team operations use the schema: draft, approve_paired,
approve_ref_only, approve_orphan, withdraw, sync_from_team. Resolve reference-only values from the unique earlier-shift
draft; for sync_from_team keep value null and retain its literal source anchors. Absent earlier-shift
draft means approve_orphan; its private archive status is unknown. status is draft/approved/withdrawn, and withdrawal value
is null with withdraw_target {team,scope,field}. Optional source_team/source_phase/withdraw_target may be null or omitted.
Notice operations use the notice_fields schema, preserving named capacity numbers, amendment order and literal evidence.
For relative_actual, field_incident, lab_evidence and emergency_recheck extract ONLY the stated source anchors,
actual_dispatched basis, offsets, formulas and filters; never simulate other districts or fill a resolved value or lot_id.
Flag ambiguity if public evidence permits multiple readings. Extract ONLY target_messages; public_context is reference
material, not additional extraction targets. Return {messages:[{desk,msg_id,operations,reviewer_ambiguous_flag,comment?}]}.
No private answers or labels are present. Use validate_extraction_schema.py to check format before delivery."""
BLIND_INSTRUCTIONS += """
Hallway speculation without an actually filed proposal, youth/junior/exhibition scrimmages or
practice clinics, 2025/prior-season anecdotes, break-room logistics without a formal shift capacity
table, and routine workshop bench checks are non-operative: operations: [] and reviewer_ambiguous_flag: false.
Relative source_field may be lot_rack, lot_serial (starting serial / 100), kit (offset 0, actual
dispatched kit), badge_clerk or handoff_desk. Extract anchors and offsets without computing values.
Laboratory filters allow seal_color, calibration_rack, calibration_rack_min/max, serial_band,
serial_band_min/max and factory_date_min/max, with inclusive bounds.
Formal approvals, withdrawals and syncs arriving in Shift 8 remain atomic operations to extract;
historical cutoff rules apply only to answering audits, not to operation extraction.
An emergency recheck uses the affected_phase actually stated, which can be qualifier or invitational.
"""
TRANSLATION_INSTRUCTIONS = """Rewrite text only; return desk, shift, msg_id, channel and text.
Preserve every operation and literal anchor. Reference-only approvals and syncs must not expose
resolved values; relative rules must not expose results or lot IDs. No internal command IDs,
orphan labels, archive outcomes, or hints about verification. Paired and orphan approvals have
the same formal voice. Written kits use P1/P-1 etc; phone/radio may use Papa-one/Foxtrot-four.
No isolated E/W/N/S. Vary the channel voice naturally. Retain team numbers and every numeric bound.
Gossip uses its natural business boundary: hallway speculation, youth/exhibition activity,
2025 reminiscences, lunch-room logistics or routine training maintenance. It may mention the
same real team/field as an actual instruction. Do not append meta-disclaimers such as 'nothing
was entered in the draft register', 'changes no slots', 'no ledger action follows', 'no defect
finding', 'not this season's competition', or 'duty roster remains unchanged'. Pure gossip must
not use formal approval, withdrawal, quarantine or capacity language. Preserve the decoy value.
For lot_serial, state starting serial / 100, offset and 10 + ((result - 10) modulo 90).
For relative kit, state copying the actual dispatched kit, including downgrades, with offset 0.
Keep each laboratory filter, including multi-column inclusive ranges, in one formal sentence
starting 'Laboratory evidence for case CASE:'. Do not repeat live factory attribute pairs in
mixed conversation; only the stated laboratory filter values are exempted by lint.
Emergency recheck formulas must preserve the actual affected_phase in both the selection and
the affected team's crate-tag source. Shift 8 operations remain real instructions. Run lint-shard.
"""

def semantics(c):
    c=asdict(c) if not isinstance(c,dict) else c
    kind=c["kind"]
    if kind not in TEAM_KINDS:
        return dict(c)
    return dict(kind=kind,status="draft" if kind == "draft" else "withdrawn" if kind == "withdraw" else "approved",
        team=c["team"],scope=c["scope"],field=c["field"],value=None if kind == "sync_from_team" else c["value"],
        source_team=c.get("source_team"),source_phase=c.get("source_phase"),
        withdraw_target={k:c[k] for k in ("team","scope","field")} if kind == "withdraw" else None)

def shards(districts):
    # Four balanced translation shards; review is independently split by district.
    keys={name:[(name,m.msg_id) for m in d.messages] for name,d in districts.items()}
    result={}
    for a,b,large_a,large_b,small in (("part_a","part_b","District 01","District 02","District 05"),
                                    ("part_c","part_d","District 03","District 04","District 06")):
        split=len(keys[small])//2
        result[a]=keys[large_a]+keys[small][:split]
        result[b]=keys[large_b]+keys[small][split:]
    return result

def operations(d,m):
    by={c.cmd_id:c for c in d.commands}
    return [semantics(by[x]) for x in m.commands] + m.operations

def export_workspaces(out_dir):
    c=Circuit()
    plans={(d.desk,m.msg_id):(d,m) for d in c.districts.values() for m in d.messages}
    rows={(r["desk"],r["msg_id"]):r for r in corpus.default_rows(c.districts)}
    answers={}
    for t in range(1,49):
        answers[str(t)]=c.expected(t)
        c.submission(t,answers[str(t)])
    meta=dict(material=S1V2_MATERIAL,scoring=S1V2_SCORING,seed=c.seed,variant=c.variant,
        districts={n:d.to_dict() for n,d in c.districts.items()},schedule=c.schedule,
        messages=[dict(desk=d.desk,msg_id=m.msg_id,operations=operations(d,m),is_gossip_only=m.is_gossip_only,mixed_gossip=m.mixed_gossip,gossip_plan=m.gossip_plan)
                  for d,m in plans.values()],answers=answers,mystery_arcs=MYSTERY_ARCS,npcs=NPCS,
        parts={p:[list(k) for k in keys] for p,keys in shards(c.districts).items()})
    out=Path(out_dir)
    out.mkdir(parents=True,exist_ok=True,mode=0o700)
    corpus.write(out/"meta_ground_truth.json",meta)
    (out/"meta_ground_truth.json").chmod(0o600)
    counts={}
    for part,keys in shards(c.districts).items():
        packets=[]
        for key in keys:
            d,m=plans[key]
            commands={x.cmd_id:x for x in d.commands}
            contexts=[]
            for ident in m.commands:
                cmd=commands[ident]
                if cmd.ref:
                    contexts.append(dict(referenced_operation=asdict(commands[cmd.ref])))
                if cmd.kind == "sync_from_team":
                    contexts.append(dict(source_team=cmd.source_team,source_phase=cmd.source_phase,
                        source_configuration=d.expected(cmd.source_team,cmd.source_phase,cmd.shift,before=d.commands.index(cmd))))
            packets.append(dict(**rows[key],rhetoric=m.rhetoric,operations=operations(d,m),
                reference_context=contexts,is_gossip_only=m.is_gossip_only,mixed_gossip=m.mixed_gossip,gossip_plan=m.gossip_plan))
        corpus.write(out/f"translate_{part}.json",dict(material=S1V2_MATERIAL,part=part,rules=RULES,npcs=NPCS,mystery_arcs=MYSTERY_ARCS,
            instructions=TRANSLATION_INSTRUCTIONS,
            opening_rosters={n:dict(date=d.roster_date,teams=d.roster) for n,d in c.districts.items()},messages=packets))
        counts[part]=len(keys)
    messages=[m for d in c.districts.values() for m in d.messages]
    business=sum(not m.is_gossip_only for m in messages)
    pure=sum(m.is_gossip_only for m in messages)
    return dict(output=str(out),business=business,pure_gossip=pure,gossip_ratio=pure/len(messages),
                mixed_gossip=sum(m.mixed_gossip for m in messages),messages=len(c.messages),parts=counts)

def lint_shard(part,path):
    ds,_=generate()
    rows=corpus.rows_from(json.loads(Path(path).read_text()))
    if part not in PARTS: raise ValueError("Unknown translation part")
    return corpus.lint(ds,rows,keys=set(shards(ds)[part]))

def merge_and_lint(parts,out):
    if len(parts) != 4: raise ValueError("Exactly four parts required")
    rows=[]
    for part,path in zip(PARTS,parts):
        report=lint_shard(part,path)
        if not report["ok"]: return report
        rows += [{k:r[k] for k in PUBLIC_FIELDS} for r in corpus.rows_from(json.loads(Path(path).read_text()))]
    ds,_=generate()
    report=corpus.lint(ds,rows)
    corpus.write(Path(out).with_suffix(".lint.json"),report)
    if report["ok"]:
        corpus.write(out,dict(material=S1V2_MATERIAL,messages=sorted(rows,key=lambda r:(r["desk"],r["msg_id"]))))
    return report

def export_blind_packets(corpus_path,out_dir):
    out_dir=Path(out_dir)
    allowed={f"blind_d{i:02}.json" for i in range(1,7)}|{"validate_extraction_schema.py"}
    if out_dir.is_symlink() or (out_dir.exists() and any(p.name not in allowed or p.is_symlink() or not p.is_file() for p in out_dir.iterdir())):
        raise ValueError("Blind destination must contain only blind deliverables; separate it from truth metadata and audit reports")
    out_dir.mkdir(parents=True,exist_ok=True,mode=0o700)
    c=Circuit(corpus_path=corpus_path)
    rows={(r["desk"],r["msg_id"]):{k:r[k] for k in PUBLIC_FIELDS} for r in c.messages}
    counts={}
    for i,(name,d) in enumerate(c.districts.items(),1):
        targets=[rows[(name,m.msg_id)] for m in d.messages]
        context=[{k:doc[k] for k in ("doc_id","desk","shift","subject","text")} for doc in c.bundle["documents"]
                 if not doc["msg_id"].startswith("M") and (doc["desk"] == name or doc["doc_id"] == "League/Opening")]
        filename=f"blind_d{i:02}.json"
        corpus.write(out_dir/filename,dict(material=S1V2_MATERIAL,district=name,rules=RULES,
            instructions=BLIND_INSTRUCTIONS,extraction_schema=SCHEMA,
            opening_rosters={name:dict(date=d.roster_date,teams=d.roster)},
            target_messages=targets,public_context=context))
        counts[filename]=len(targets)
    (out_dir/"validate_extraction_schema.py").write_text(Path(__file__).with_name("extraction_schema.py").read_text())
    return dict(output=str(out_dir),packets=counts)

def canonical_value(value,field):
    if value is None: return None
    if not isinstance(value,str): raise ValueError("values must be strings")
    if field == "kit":
        value=re.sub(r"[ -]","",value.lower()).replace("foxtrot","f").replace("papa","p").replace("one","1").replace("four","4").upper()
    if field not in FIELDS or value not in DOMAINS[FIELDS.index(field)]:
        raise ValueError("Value outside canonical domain")
    return value

def normalize_operation(op):
    if not isinstance(op,dict): raise ValueError("Operation must be an object")
    if op.get("kind") not in TEAM_KINDS: return op
    allowed=set(semantics(dict(kind="draft",team="10",scope="all season",field="kit",value="P1")))
    if set(op)-allowed or not {"kind","status","team","scope","field","value"} <= set(op):
        raise ValueError("Invalid semantic fields")
    result={k:op.get(k) for k in allowed}
    result["value"]=canonical_value(result["value"],result["field"])
    return result

def diff_blind_audit(meta_path,extraction_paths):
    meta=json.loads(Path(meta_path).read_text())
    paths=[extraction_paths] if isinstance(extraction_paths,(str,Path)) else extraction_paths
    if not paths:
        raise ValueError("At least one extraction file required")
    all_expected={(r["desk"],r["msg_id"]):r["operations"] for r in meta["messages"]}
    files=[(str(path),corpus.rows_from(json.loads(Path(path).read_text()))) for path in paths]
    keys={(r.get("desk"),r.get("msg_id")) for _,rows in files for r in rows}
    names={k[0] for k in keys}
    # One district is a debugging unit; multi-file or multi-district runs must cover all six.
    debug=len(paths) == 1 and len(names) == 1
    expected={k:v for k,v in all_expected.items() if not debug or k[0] in names}
    reports=[]; all_seen=set()
    for path,rows in files:
        passed,problems=[],[]
        for row in rows:
            key=row.get("desk"),row.get("msg_id")
            detail=dict(desk=key[0],msg_id=key[1])
            if key in all_seen or key not in expected:
                problems.append(dict(**detail,reason="duplicate or unexpected message")); continue
            all_seen.add(key)
            try:
                validate({"messages":[row]})
                actual=[normalize_operation(x) for x in row["operations"]]
                if row["reviewer_ambiguous_flag"] is not False or actual != expected[key]:
                    problems.append(dict(**detail,reason="ambiguous or semantic mismatch",expected=expected[key],actual=actual))
                else:
                    passed.append(detail)
            except (ValueError,KeyError,TypeError) as exc:
                problems.append(dict(**detail,reason=str(exc)))
        reports.append(dict(file=path,ok=not problems,passed=passed,problems=problems))
    missing=[dict(desk=k[0],msg_id=k[1],reason="missing message") for k in sorted(set(expected)-all_seen)]
    problems=[x for r in reports for x in r["problems"]]+missing
    return dict(ok=not problems,scope="single_district_debug" if debug else "full_season",reviews=reports,
                passed=[x for r in reports for x in r["passed"]],problems=problems)

def export_peak_state(out):
    from .player import PublicPlayer
    c=Circuit(note_budget="loose_120")
    peaks=[]
    for turn in range(1,49):
        c.prompt(turn)
        player=PublicPlayer()
        form=player.answer(c.tool)
        size=sum(map(len,c.notebook.values()))
        peaks.append((size,turn,deepcopy(player.book),deepcopy(c.notebook)))
        c.tool("s1v2_submit_window",form)
    size,turn,state,notes=max(peaks,key=lambda x:x[0])
    max_key=max(len(text) for _,_,_,notebook in peaks for text in notebook.values())
    max_keys=max(len(notebook) for _,_,_,notebook in peaks)
    result=dict(material=S1V2_MATERIAL,turn=turn,total_chars=size,max_key_chars=max_key,max_keys=max_keys,window_range=[1,48],
        state_description=[
            "Dated rosters and valid baseline slip coverage only; original-order authorization history, pending drafts and archive outcomes.",
            "Completed physical recipient configurations and lots, needed by subsequent literal relative rules and field evidence.",
            "Shared lot metadata, available quantities, end-of-window +10 returns, permanent quarantine, open forensic cases and inferred faults.",
            "Remaining master schedule, current local shifts and published capacity/allocation amendments; no unread operations or future answers."
        ],snapshot=state,readable_notes=notes,note_key_chars={k:len(v) for k,v in notes.items()})
    corpus.write(out,result)
    return dict(output=str(out),turn=turn,total_chars=size,keys=len(notes),max_key_chars=max_key,max_keys=max_keys)

def export_rewrites(meta_path,corpus_path,reports,out):
    meta=json.loads(Path(meta_path).read_text())
    failed=set()
    for path in reports:
        report=json.loads(Path(path).read_text())
        failed.update((r["desk"],r["msg_id"]) for r in report["problems"])
    rows={(r["desk"],r["msg_id"]):r for r in corpus.rows_from(json.loads(Path(corpus_path).read_text()))}
    plans={(r["desk"],r["msg_id"]):r for r in meta["messages"]}
    result=dict(material=S1V2_MATERIAL,instructions="Rewrite only rejected messages. Preserve exact semantics and gossip plan; run lint-shard and rerun both blind reviewers.",
        rules=RULES,
        opening_rosters={n:dict(date=d["roster_date"],teams=d["roster"]) for n,d in meta["districts"].items()},
        messages=[dict(**rows[k],required=plans[k],original_sha256=corpus.digest(rows[k]["text"]),
            reference_context=[r for key,r in rows.items() if key[0] == k[0] and key[1] < k[1]])
            for k in sorted(failed) if k in rows])
    corpus.write(out,result)
    return dict(output=str(out),messages=len(result["messages"]))

def apply_rewrites(corpus_path,rewrites_path):
    value=json.loads(Path(corpus_path).read_text())
    rows=corpus.rows_from(value)
    index={(r["desk"],r["msg_id"]):r for r in rows}
    changed=set()
    for r in corpus.rows_from(json.loads(Path(rewrites_path).read_text())):
        k=r["desk"],r["msg_id"]
        if k not in index or k in changed or corpus.digest(index[k]["text"]) != r.get("original_sha256"):
            raise ValueError("Unknown, duplicate or stale rewrite")
        index[k]["text"]=r["text"]
        changed.add(k)
    ds,_=generate()
    report=corpus.lint(ds,rows)
    if not report["ok"]: raise ValueError(json.dumps(report))
    corpus.write(corpus_path,value)
    return dict(ok=True,messages=len(changed))

def fingerprints():
    c=Circuit()
    result=dict(material=S1V2_MATERIAL,scoring=S1V2_SCORING,rules_sha256=corpus.digest(RULES),
        tools_sha256=corpus.digest(json.dumps(SPECS,sort_keys=True)),
        public_bundle_sha256=corpus.digest(json.dumps(c.bundle,sort_keys=True)),
        messages={r["desk"]+"/"+r["msg_id"]:corpus.digest(r["text"]) for r in c.messages},prompts={})
    result["implementation_sha256"]={name:corpus.digest(Path(__file__).with_name(name).read_text())
        for name in ("runtime.py","schema.py","rules.py","tools.py","circuit.py","verifier.py","physics.py","generator.py","events.py","layout.py","scenario.py","corpus.py","player.py","notebook.py","engine.py","eval_runner.py","extraction_schema.py","pipeline.py","baselines.py","difficulty.py")}
    for turn in range(1,49):
        result["prompts"][str(turn)]=corpus.digest(c.prompt(turn))
        c.submission(turn,c.expected(turn))
    root=Path(__file__).resolve().parents[2]
    result["legacy_s1"]={str(p.relative_to(root)):corpus.digest(p.read_text()) for p in sorted((root/"tasks/s1").rglob("*")) if p.is_file() and "__pycache__" not in p.parts}
    for filename in ("tests/test_public_protocol.py","tests/english-materials.json"):
        result["legacy_s1"][filename]=corpus.digest((root/filename).read_text())
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("export-workspaces"); p.add_argument("--out-dir",required=True)
    p=sub.add_parser("lint-shard"); p.add_argument("--part",choices=PARTS,required=True); p.add_argument("--input",required=True)
    p=sub.add_parser("merge-and-lint"); p.add_argument("--parts",nargs=4,required=True); p.add_argument("--out",required=True)
    p=sub.add_parser("export-blind-packets"); p.add_argument("--corpus",required=True); p.add_argument("--out-dir",required=True)
    p=sub.add_parser("diff-blind-audit"); p.add_argument("--meta",required=True); p.add_argument("--extractions",nargs="+",required=True); p.add_argument("--out")
    p=sub.add_parser("export-rewrites"); p.add_argument("--meta",required=True); p.add_argument("--corpus",required=True); p.add_argument("--reports",nargs="+",required=True); p.add_argument("--out",required=True)
    p=sub.add_parser("apply-rewrites"); p.add_argument("--corpus",required=True); p.add_argument("--rewrites",required=True)
    sub.add_parser("list-slips")
    p=sub.add_parser("export-peak-state"); p.add_argument("--out",required=True)
    p=sub.add_parser("freeze"); p.add_argument("--out",default="tests/s1v2-materials.json")
    p=sub.add_parser("export-runtime"); p.add_argument("--out",required=True)
    a=parser.parse_args()
    if a.command == "export-workspaces": result=export_workspaces(a.out_dir)
    elif a.command == "lint-shard": result=lint_shard(a.part,a.input)
    elif a.command == "merge-and-lint": result=merge_and_lint(a.parts,a.out)
    elif a.command == "export-blind-packets": result=export_blind_packets(a.corpus,a.out_dir)
    elif a.command == "diff-blind-audit":
        result=diff_blind_audit(a.meta,a.extractions)
        if a.out: corpus.write(a.out,result)
    elif a.command == "export-rewrites": result=export_rewrites(a.meta,a.corpus,a.reports,a.out)
    elif a.command == "apply-rewrites": result=apply_rewrites(a.corpus,a.rewrites)
    elif a.command == "export-peak-state": result=export_peak_state(a.out)
    elif a.command == "list-slips":
        result=[dict(**r,original_sha256=corpus.digest(r["text"])) for r in corpus.rows_from(json.loads((corpus.DATA/"corpus.json").read_text())) if r["channel"] == "slip"]
    elif a.command == "freeze":
        result=fingerprints(); corpus.write(a.out,result); result=dict(output=a.out,messages=len(result["messages"]))
    else:
        corpus.write(a.out,Circuit().bundle); result=dict(output=a.out)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if isinstance(result,dict) and result.get("ok") is False: raise SystemExit(1)
if __name__ == "__main__": main()
