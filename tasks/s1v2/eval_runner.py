"""One-thread native Codex evaluation through isolated Docker; fully offline replay."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
from pathlib import Path
import time
from tasks.protocol import S1V2_MATERIAL,S1V2_SCORING,S1V2_INTERFACE,S1V2_HANDOVER
from . import corpus
from .circuit import Circuit
from .engine import IMAGE,exchange,open_engine
from .schema import RULES,NOTE_BUDGETS,DEFAULT_NOTE_BUDGET,note_limits
from .tools import SPECS
from .player import PublicPlayer
from .rules import SIMULATION_NOTICE

DISABLED_FEATURES = ("js_repl", "code_mode", "code_mode_only", "code_mode_host",
    "code_mode_interrupt", "unified_exec", "unified_exec_tty", "goals", "view_image",
    "multi_agent_v2_dynamic_tools", "incremental_tools", "incremental_tools_legacy",
    "deferred_tool_world_state")


def native_terminal(events):
    """S1v2-only strict execution fence and native terminal classification."""
    allowed = {s["name"] for s in SPECS}
    terminal = None
    start_id = None
    interrupted = False
    for event in events:
        msg = event["message"]; p = msg.get("params", {}); method = msg.get("method")
        if method in ("item/started", "item/completed", "item/tool/call", "turn/completed"):
            if event["direction"] != "recv" or terminal is not None:
                raise ValueError("Native action after terminal or in wrong direction")
        if method == "turn/start":
            if start_id is not None or event["direction"] != "send":
                raise ValueError("Duplicate or invalid native start")
            start_id = msg["id"]
        if method == "turn/interrupt" and event["direction"] == "send":
            interrupted = True
        if method == "item/tool/call":
            if str(p.get("callId", "")).startswith("exec-") or p.get("tool") not in allowed:
                raise ValueError("Direct tool calls only")
        if method in ("item/started", "item/completed"):
            item = p["item"]
            if str(item.get("id", "")).startswith("exec-") or str(item.get("callId", "")).startswith("exec-"):
                raise ValueError("Direct tool calls only")
            if item["type"] not in ("userMessage", "agentMessage", "reasoning", "dynamicToolCall", "contextCompaction", "plan"):
                raise ValueError("Unexpected native action " + item["type"])
            if item["type"] == "dynamicToolCall" and item.get("tool") not in allowed:
                raise ValueError("Unexpected native tool")
        status = None
        if method == "turn/completed":
            status = p["turn"]["status"]
        elif start_id is not None and event["direction"] == "recv" and method is None and msg.get("id") == start_id and "error" in msg:
            status = "failed"
        if status is not None:
            if terminal is not None:
                raise ValueError("Duplicate native terminal")
            terminal = status
    if terminal == "interrupted" and interrupted:
        return "deadline"
    if terminal == "failed":
        return "provider_block"
    if terminal == "completed":
        return None
    raise ValueError("Missing or unsupported native terminal")

def lines(path):
    with Path(path).open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]

def log(path,value):
    with Path(path).open("a",encoding="utf-8") as f:
        f.write(json.dumps(value,ensure_ascii=False)+"\n")

def usage_summary(run,meta):
    if meta["provider"] == "codex":
        from tasks.codex_trace import native_usage
        usage_meta=meta if meta.get("status")=="complete" else dict(meta,status="technical_failure")
        return native_usage(run,usage_meta)
    return dict(compact_events=0,tool_calls=sum(len(lines(path)) for path in (run/"trace").glob("tools-*.jsonl")),
                note="Deterministic public-tool baseline; no model or synthetic compaction events")

def run_task(run,provider="codex",*,model="gpt-6.1-terra",effort="medium",compact_at=None,
             image=IMAGE,engine_factory=open_engine,response_override=None,max_turn_seconds=1200,note_budget=DEFAULT_NOTE_BUDGET):
    if compact_at is not None and (type(compact_at) is not int or compact_at <= 0):
        raise ValueError("compact_at must be None or a positive integer")
    run=Path(run)
    run.mkdir(parents=True,exist_ok=False,mode=0o700)
    (run/"trace").mkdir()
    c=Circuit(note_budget=note_budget)
    corpus.write(run/"materials/corpus.json",dict(material=S1V2_MATERIAL,messages=c.messages))
    corpus.write(run/"materials/manual_patches.json",[])
    started=time.monotonic()
    with ExitStack() as stack:
        process,image_id=stack.enter_context(engine_factory(image))
        if exchange(process,"configure",note_budget) != dict(note_budget=note_budget,limits=note_limits(note_budget)):
            raise ValueError("Host/container note budget differs")
        meta=dict(task="s1v2",material=S1V2_MATERIAL,scoring=S1V2_SCORING,interface=S1V2_INTERFACE,
            handover=S1V2_HANDOVER,history="continuous",backend="docker",image=image_id,
            provider=provider,model=model if provider == "codex" else "public-tool-oracle",
            effort=effort if provider == "codex" else None,compact_at=compact_at,turns=[],sessions=[],
            status="running",budget_terminal="running",corpus_sha256=corpus.digest((run/"materials/corpus.json").read_text()),
            bundle_sha256=corpus.digest(json.dumps(c.bundle,sort_keys=True)),note_budget=note_budget,note_limits=note_limits(note_budget))
        corpus.write(run/"manifest.json",meta)
        try:
            if provider == "codex":
                from tasks.codex_client import Client
                client=stack.enter_context(Client(run,model,effort,single_agent=True,compact_at=compact_at,
                    extra_disabled_features=DISABLED_FEATURES,strict_direct_tools=True))
                session=client.start(RULES,SPECS,language="en",seat_instructions=SIMULATION_NOTICE)
            elif provider == "oracle":
                client=PublicPlayer()
                session="public-tools-continuous"
            else:
                raise ValueError("Use codex or oracle")
            meta["sessions"]=[dict(start_turn=1,session=session)]
            corpus.write(run/"manifest.json",meta)
            provider_blocks = 0
            for turn in range(1,49):
                prompt=exchange(process,"prompt",turn)
                if prompt != c.prompt(turn): raise ValueError("Host/container opening differs")
                (run/"trace"/f"prompt-{turn}.txt").write_text(prompt)
                journal=[]
                (run/"trace"/f"tools-{turn}.jsonl").touch()
                def call(name,args):
                    record=dict(turn=turn,index=len(journal)+1,tool=name,arguments=args)
                    try:
                        value=exchange(process,"tool",name,args)
                    except ValueError as exc:
                        try: c.tool(name,args)
                        except ValueError as host:
                            if str(host) != str(exc): raise RuntimeError("Host/container errors differ") from exc
                        else: raise RuntimeError("Container rejected host-valid tool")
                        record["error"]=str(exc)
                    else:
                        if value != c.tool(name,args): raise ValueError("Host/container tool result differs")
                        record["value"]=value
                    journal.append(record)
                    log(run/"trace"/f"tools-{turn}.jsonl",record)
                    if "error" in record: raise ValueError(record["error"])
                    return record["value"]
                if provider == "codex":
                    terminal_reason = None
                    try:
                        answer,usage=client.turn(turn,prompt,call,deadline=time.monotonic()+max_turn_seconds)
                    except RuntimeError:
                        # Only a native provider failure is recoverable. Host/container
                        # divergence and transport corruption remain fatal.
                        terminal_reason = native_terminal(lines(run/"trace"/f"turn-{turn}.jsonl"))
                        if terminal_reason != "provider_block":
                            raise
                        answer,usage = None,None
                    if answer is None and terminal_reason is None:
                        terminal_reason = "deadline"
                    if native_terminal(lines(run/"trace"/f"turn-{turn}.jsonl")) != terminal_reason:
                        raise ValueError("Client/native terminal differs")
                    provider_blocks += terminal_reason == "provider_block"
                else:
                    terminal_reason = None
                    form=client.answer(call)
                    if response_override: form=response_override(turn,form)
                    call("s1v2_submit_window",form)
                    answer,usage="Window sealed.",None
                forfeit_reason = None
                if c.next_turn == turn:
                    forfeit_reason = terminal_reason or "no_submit"
                    receipt = exchange(process,"forfeit",turn,forfeit_reason)
                    if c.forfeit(turn,forfeit_reason) != receipt:
                        raise ValueError("Host/container forfeit differs")
                    corpus.write(run/"trace"/f"forfeit-{turn}.json",dict(turn=turn,reason=forfeit_reason,
                        receipt_sha256=corpus.digest(json.dumps(receipt,sort_keys=True)),
                        native_sha256=corpus.digest((run/"trace"/f"turn-{turn}.jsonl").read_text())))
                if c.next_turn != turn+1: raise ValueError("Unexpected window progression")
                corpus.write(run/f"receipt-{turn}.json",c.receipts[-1])
                corpus.write(run/"trace"/f"answer-{turn}.json",dict(answer=answer,usage=usage,terminal_reason=terminal_reason))
                meta["turns"].append(dict(turn=turn,session=session,attempts=[turn],tool_calls=len(journal),forfeit_reason=forfeit_reason))
                corpus.write(run/"manifest.json",meta)
                if provider_blocks > 4:
                    raise RuntimeError("Provider block limit exceeded")
            grade=c.score(c.receipts)
            corpus.write(run/"grade.json",grade)
            meta.update(status="complete",budget_terminal="complete",elapsed_seconds=round(time.monotonic()-started,3),
                cost_usd=None,cost_note="Native token usage retained; no unverified price estimate")
            meta["usage"]=usage_summary(run,meta)
            meta["compact_events"]=meta["usage"]["compact_events"]
            meta["native_compaction_requirement_met"]=(compact_at is None or meta["compact_events"]>0) if provider == "codex" else None
            corpus.write(run/"manifest.json",meta)
        except BaseException as exc:
            meta.update(status="failed",budget_terminal="failed",error_type=type(exc).__name__,error=str(exc),
                elapsed_seconds=round(time.monotonic()-started,3),cost_usd=None,
                cost_note="Incomplete run; retained observed usage, without a price assumption")
            if provider != "codex" or (run/"trace/threads.jsonl").exists():
                try:
                    meta["usage"]=usage_summary(run,meta)
                    meta["compact_events"]=meta["usage"]["compact_events"]
                except (ValueError,KeyError,OSError) as usage_error:
                    meta["usage_error"]=str(usage_error)
            corpus.write(run/"manifest.json",meta)
            raise
    replay(run)
    return grade

def replay(run):
    run=Path(run)
    meta=json.loads((run/"manifest.json").read_text())
    compact_at = meta.get("compact_at")
    if "compact_at" not in meta or (compact_at is not None and (type(compact_at) is not int or compact_at <= 0)):
        raise ValueError("Invalid compaction configuration")
    fixed=dict(task="s1v2",material=S1V2_MATERIAL,scoring=S1V2_SCORING,interface=S1V2_INTERFACE,
        handover=S1V2_HANDOVER,history="continuous",backend="docker",status="complete",budget_terminal="complete")
    if any(meta.get(k)!=v for k,v in fixed.items()) or meta.get("provider") not in ("oracle","codex"):
        raise ValueError("Manifest protocol differs")
    import re
    if not re.fullmatch(r"sha256:[0-9a-f]{64}",meta.get("image","")): raise ValueError("Image digest missing")
    if corpus.digest((run/"materials/corpus.json").read_text()) != meta["corpus_sha256"]: raise ValueError("Corpus changed")
    if json.loads((run/"materials/manual_patches.json").read_text()) != []: raise ValueError("Unexpected patch overlay")
    if meta.get("note_limits") != note_limits(meta.get("note_budget")):
        raise ValueError("Note budget differs")
    c=Circuit(corpus_path=run/"materials/corpus.json",patches_path=run/"materials/manual_patches.json",note_budget=meta["note_budget"])
    if corpus.digest(json.dumps(c.bundle,sort_keys=True)) != meta["bundle_sha256"]: raise ValueError("Bundle changed")
    if [x.get("turn") for x in meta["turns"]] != list(range(1,49)): raise ValueError("Incomplete season")
    expected_tools={f"tools-{i}.jsonl" for i in range(1,49)}
    if {p.name for p in (run/"trace").glob("tools-*.jsonl")} != expected_tools:
        raise ValueError("Unlisted or missing tool journal")
    sessions=meta["sessions"]
    if len(sessions)!=1 or sessions[0]["start_turn"]!=1: raise ValueError("Exactly one continuous session required")
    session=sessions[0]["session"]
    if meta["provider"]=="codex":
        if {p.name for p in (run/"trace").glob("turn-*.jsonl")} != {f"turn-{i}.jsonl" for i in range(1,49)}:
            raise ValueError("Unlisted or missing native turn")
        threads=lines(run/"trace/threads.jsonl")
        if len(threads)!=1: raise ValueError("Exactly one native thread required")
        thread=threads[0]
        fixed_thread=dict(thread=session,model=meta["model"],effort=meta["effort"],tools=[s["name"] for s in SPECS],
                          context=RULES,sandbox="workspace-write",environments=[],developer_instructions=SIMULATION_NOTICE)
        if any(thread.get(k)!=v for k,v in fixed_thread.items()): raise ValueError("Thread contract differs")
    forfeits = {f"forfeit-{e['turn']}.json" for e in meta["turns"] if e.get("forfeit_reason")}
    if {p.name for p in (run/"trace").glob("forfeit-*.json")} != forfeits:
        raise ValueError("Unlisted or missing forfeit control")
    provider_blocks = 0
    for turn,entry in enumerate(meta["turns"],1):
        if entry["session"]!=session or entry["attempts"]!=[turn]: raise ValueError("Thread or attempt changed")
        prompt=c.prompt(turn)
        if (run/"trace"/f"prompt-{turn}.txt").read_text()!=prompt: raise ValueError("Public opening changed")
        journal=lines(run/"trace"/f"tools-{turn}.jsonl")
        if len(journal)!=entry["tool_calls"]: raise ValueError("Tool count differs")
        for idx,row in enumerate(journal,1):
            if row["turn"]!=turn or row["index"]!=idx: raise ValueError("Reordered tool journal")
            try: value=c.tool(row["tool"],row["arguments"])
            except ValueError as exc:
                if set(row)!={"turn","index","tool","arguments","error"} or row["error"]!=str(exc): raise ValueError("Tool error differs") from exc
            else:
                if set(row)!={"turn","index","tool","arguments","value"} or row["value"]!=value: raise ValueError("Tool result differs")
        reason = entry.get("forfeit_reason")
        receipt = json.loads((run/f"receipt-{turn}.json").read_text())
        if reason:
            if meta["provider"] != "codex" or c.next_turn != turn:
                raise ValueError("Forfeit cannot replace a sealed window")
            control = json.loads((run/"trace"/f"forfeit-{turn}.json").read_text())
            expected_control = dict(turn=turn,reason=reason,
                receipt_sha256=corpus.digest(json.dumps(receipt,sort_keys=True)),
                native_sha256=corpus.digest((run/"trace"/f"turn-{turn}.jsonl").read_text()))
            if control != expected_control: raise ValueError("Forfeit control differs")
            c.forfeit(turn,reason)
        if c.next_turn!=turn+1: raise ValueError("Window not sealed")
        if c.receipts[-1]!=receipt: raise ValueError("Receipt differs")
        if meta["provider"]=="codex":
            from tasks.codex_trace import recorded_turn
            terminal_reason = native_terminal(lines(run/"trace"/f"turn-{turn}.jsonl"))
            provider_blocks += terminal_reason == "provider_block"
            if provider_blocks > 4: raise ValueError("Provider block limit exceeded")
            if reason and reason != (terminal_reason or "no_submit"):
                raise ValueError("Forfeit reason differs from native terminal")
            answer=recorded_turn(run,turn,session,prompt,{s["name"] for s in SPECS},
                interrupted=terminal_reason == "deadline",failed=terminal_reason == "provider_block")
            answer_record=json.loads((run/"trace"/f"answer-{turn}.json").read_text())
            if answer!=answer_record["answer"] or terminal_reason!=answer_record.get("terminal_reason"):
                raise ValueError("Native answer or terminal differs")
            # Bind the business journal to the raw native request/reply stream.
            calls=[]
            by_id={}
            for event in lines(run/"trace"/f"turn-{turn}.jsonl"):
                msg=event["message"]
                if msg.get("method")=="item/tool/call":
                    p=msg["params"]; call=dict(tool=p["tool"],arguments=p["arguments"])
                    calls.append(call); by_id[msg["id"]]=call
                elif event["direction"]=="send" and "result" in msg and msg.get("id") in by_id:
                    by_id[msg["id"]]["result"]=msg["result"]
            if len(calls)!=len(journal): raise ValueError("Native tool count differs")
            for native,row in zip(calls,journal):
                success="value" in row
                output=json.dumps(row["value"],ensure_ascii=False) if success else row["error"]
                expected=dict(success=success,contentItems=[dict(type="inputText",text=output)])
                if native!={"tool":row["tool"],"arguments":row["arguments"],"result":expected}:
                    raise ValueError("Native tool roundtrip differs")
    usage=usage_summary(run,meta)
    if usage!=meta["usage"] or usage["compact_events"]!=meta["compact_events"]: raise ValueError("Usage or compaction statistics differ")
    requirement=(meta["compact_at"] is None or usage["compact_events"]>0) if meta["provider"]=="codex" else None
    if meta["native_compaction_requirement_met"] != requirement: raise ValueError("Compaction qualification differs")
    grade=c.score(c.receipts)
    if grade!=json.loads((run/"grade.json").read_text()): raise ValueError("Offline grade differs")
    return grade

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--replay",type=Path)
    p.add_argument("--out-dir",type=Path,default=Path("rollout/s1v2/local-v3"))
    p.add_argument("--note-budget",choices=NOTE_BUDGETS,default=DEFAULT_NOTE_BUDGET)
    p.add_argument("--provider",choices=("codex","oracle"),default="codex")
    p.add_argument("--model",default="gpt-6.1-terra"); p.add_argument("--effort",default="medium")
    p.add_argument("--compact-at",type=int,default=None)
    p.add_argument("--workers",type=int,default=2); p.add_argument("--runs",type=int,default=1)
    p.add_argument("--image",default=IMAGE)
    a=p.parse_args()
    if a.replay:
        print(json.dumps(replay(a.replay),indent=2)); return
    if min(a.workers,a.runs)<=0 or (a.compact_at is not None and a.compact_at<=0): p.error("workers, runs and compact-at must be positive")
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        results=list(pool.map(lambda i:run_task(a.out_dir/f"run-{i+1:02}",a.provider,model=a.model,effort=a.effort,compact_at=a.compact_at,image=a.image,note_budget=a.note_budget),range(a.runs)))
    print(json.dumps(results,indent=2))
if __name__ == "__main__": main()
