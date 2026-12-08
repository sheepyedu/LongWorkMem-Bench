"""3.1 causal, scoring, execution-fence and host-forfeit regression probes."""
from copy import deepcopy
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from tasks.codex_client import Client
from tasks.s1v2 import corpus
from tasks.s1v2.circuit import Circuit
from tasks.s1v2.eval_runner import run_task, replay, DISABLED_FEATURES
from tasks.s1v2.physics import settle
from tasks.s1v2.runtime import Runtime
from tasks.s1v2.rules import SIMULATION_NOTICE
from tasks.s1v2.schema import RULES
from tasks.s1v2.tools import SPECS
from tasks.s1v2.tests.test_runner import fake_engine


class CausalTests(unittest.TestCase):
    def test_forensics_requires_dispatch_intersection(self):
        c = Circuit(); _, _, faults, states = c.canonical()
        fields = {}
        targets = dict(HARMONIC="P4-L1", REGULATOR="F1-L1", STABILITY="P1-L1")
        for d in c.districts.values():
            for m in d.messages:
                for op in m.operations:
                    if op["kind"] == "field_incident":
                        fields[op["case"]] = op
        for d in c.districts.values():
            for m in d.messages:
                for op in m.operations:
                    if op["kind"] != "lab_evidence":
                        continue
                    f = op["filters"]
                    matches = {l["lot_id"] for l in c.bundle["lots"] if l["seal_color"] == f["seal_color"]
                        and f["factory_date_min"] <= l["factory_date"] <= f["factory_date_max"]}
                    self.assertGreaterEqual(len(matches), 3)
                    self.assertGreaterEqual(len({l.split("-")[0] for l in matches}), 2)
                    field = fields[op["case"]]
                    turn = c.schedule.index((d.desk, m.shift)) + 1
                    groups = [{v[4] for t in s["teams"] if (v := states[turn-1][s["desk"]]["actual"][s["phase"]].get(t))}
                              for s in field["sources"]]
                    candidates = set.intersection(*groups) if field["relation"] == "intersection" else set.union(*groups)
                    self.assertEqual(matches & candidates, {targets[op["case"]]})
                    self.assertEqual(faults[targets[op["case"]]], turn)

    def test_lead_one_and_incident_exposure(self):
        c = Circuit(); count = 0
        for d in c.districts.values():
            for m in d.messages:
                for op in m.operations:
                    if op["kind"] == "capacity":
                        count += 1
                        self.assertEqual(m.shift, op["shift"]-1)
                        self.assertEqual(len(m.operations), 1)
                    if op.get("case") in ("REGULATOR", "STABILITY"):
                        self.assertEqual(m.shift, 5)
        self.assertEqual(count, 18)
        _, _, _, states = c.canonical()
        for t, (desk, shift) in enumerate(c.schedule, 1):
            caps = states[t-1][desk].get("capacities", {})
            self.assertNotIn(str(shift), caps)
            if shift in (3, 4, 6):
                self.assertIn(str(shift+1), caps)

    def test_finite_rotation_and_return_reentry(self):
        c = Circuit(); forms, _, _, states = c.canonical()
        for kit in ("P1", "F1"):
            self.assertEqual([l["available"] for l in c.bundle["lots"] if l["kit"] == kit], [12,8,8,40])
            sequence = [v[4] for t, f in enumerate(forms, 1) if c.turn_data(t)["mode"] == "orders"
                        for row in f["orders"].values() for v in row.values() if v[0] == kit]
            self.assertTrue(all(kit+"-L"+str(i) in sequence for i in (1,2,3)))
            zero = next(i for i, s in enumerate(states) if s["_league"]["stock"][kit+"-L1"] == 0)
            returned = next(i for i in range(zero+1,len(states)) if states[i]["_league"]["stock"][kit+"-L1"] > 0)
            self.assertTrue(any(v[4] == kit+"-L1" for t,f in enumerate(forms,1) if t > returned+1
                and c.turn_data(t)["mode"] == "orders" for row in f["orders"].values() for v in row.values()))
        for turn, f in enumerate(forms, 1):
            c.submission(turn, f)
        score = c.score(c.receipts)
        self.assertEqual(score["total"], 100)
        self.assertTrue(all(r["failed_fulfillments"] == 0 for r in score["turns"]))
        self.assertEqual([score[k] for k in ("shipment_points","historical_points","registration_points","forensics_points","verify_points")], [60,15,7,10,8])

    def test_paper_single_wrong_field_loses_whole_row(self):
        for shift in (1,8):
            c = Circuit()
            target = next(t for t in range(1,49) if c.turn_data(t)["shift"] == shift)
            for t in range(1,49):
                f = c.expected(t)
                if t == target:
                    v = next(iter(next(iter(f[c.turn_data(t)["section"]].values())).values()))
                    v[1] = "11" if v[1] == "10" else "10"
                c.submission(t,f)
            r = c.score(c.receipts)["turns"][target-1]
            self.assertEqual(r["hits"],r["units"]-1)


class FenceTests(unittest.TestCase):
    def test_thread_start_only_four_public_tools(self):
        with TemporaryDirectory() as tmp:
            run = Path(tmp); (run/"trace").mkdir()
            client = Client(run, strict_direct_tools=True, extra_disabled_features=DISABLED_FEATURES)
            client.desk = tmp
            client.rpc = Mock(return_value=dict(model=client.model, instructionSources=[], thread=dict(id="t"), reasoningEffort="low"))
            client.start(RULES,SPECS,language="en",seat_instructions=SIMULATION_NOTICE)
            request = client.rpc.call_args.args[1]
            self.assertEqual([s["name"] for s in request["dynamicTools"]],[s["name"] for s in SPECS])
            self.assertTrue(all(s["deferLoading"] is False for s in request["dynamicTools"]))

    def test_exec_and_unknown_tool_never_reach_runtime(self):
        for call_id, name in (("exec-injected",SPECS[0]["name"]),("normal","forfeit")):
            with TemporaryDirectory() as tmp:
                run = Path(tmp); (run/"trace").mkdir()
                client = Client(run,strict_direct_tools=True)
                client.thread = "thread"; client.specs = {s["name"]:s for s in SPECS}
                client.send = Mock(); runtime = Mock(side_effect=AssertionError("Runtime reached"))
                client.read = Mock(side_effect=[
                    dict(id=9,method="item/tool/call",params=dict(tool=name,arguments={},callId=call_id)),
                    dict(method="item/completed",params=dict(item=dict(type="agentMessage",text="Done"))),
                    dict(method="turn/completed",params=dict(turn=dict(id="native",status="completed")))])
                self.assertEqual(client.turn(1,"prompt",runtime),("Done",None))
                runtime.assert_not_called()
                self.assertEqual(client.send.call_args_list[1].args[0],dict(id=9,result=dict(success=False,
                    contentItems=[dict(type="inputText",text="Direct tool calls only")])))

    def test_feature_filter_default_unchanged(self):
        for extras in ((),DISABLED_FEATURES):
            with TemporaryDirectory() as tmp:
                run = Path(tmp); (run/"trace").mkdir()
                proc = Mock(); proc.stdin = io.StringIO(); proc.stdout = io.StringIO()
                with patch("tasks.codex_client.subprocess.check_output",return_value="code_mode_host experimental true\njs_repl removed false\nunknown stable true\n") as query, \
                     patch("tasks.codex_client.subprocess.Popen",return_value=proc) as popen, \
                     patch.object(Client,"rpc",return_value={}):
                    with Client(run,extra_disabled_features=extras): pass
                    argv = popen.call_args.args[0]
                    if extras:
                        query.assert_called_once()
                        self.assertIn("code_mode_host",argv)
                    else:
                        query.assert_not_called()
                        self.assertNotIn("code_mode_host",argv)
                    self.assertNotIn("js_repl",argv)
                    self.assertNotIn("code_mode_interrupt",argv)


class NativeFixture:
    """Small native transcript, with programmable termination before/after seal."""
    outcomes = {}
    def __init__(self,run,model,effort,**kwargs):
        self.run,self.model,self.effort = run,model,effort
        self.thread = "fixture-thread"; self.c = Circuit()
    def __enter__(self): return self
    def __exit__(self,*args): pass
    def start(self,context,specs,language,seat_instructions):
        corpus.write(self.run/"trace/threads.jsonl",dict(thread=self.thread,model=self.model,effort=self.effort,
            tools=[s["name"] for s in specs],context=context,sandbox="workspace-write",environments=[],developer_instructions=seat_instructions))
        # The registry is JSONL, not a pretty-printed JSON object.
        path=self.run/"trace/threads.jsonl"; path.write_text(json.dumps(json.loads(path.read_text()))+"\n")
        return self.thread
    def turn(self,idx,prompt,tool,deadline):
        reason, sealed = self.outcomes.get(idx,(None,True))
        tid = f"native-{idx}"; events = []
        def emit(direction,message): events.append(dict(direction=direction,message=message))
        emit("send",dict(id=idx,method="turn/start",params=dict(threadId=self.thread,input=[dict(type="text",text=prompt)],environments=[])))
        emit("recv",dict(id=idx,result=dict(turn=dict(id=tid))))
        def call(name,args,ident):
            emit("recv",dict(id=ident,method="item/tool/call",params=dict(threadId=self.thread,turnId=tid,tool=name,arguments=deepcopy(args),callId=ident)))
            try:
                value=tool(name,args); output=json.dumps(value,ensure_ascii=False); success=True
            except ValueError as exc:
                output=str(exc); success=False
            result=dict(success=success,contentItems=[dict(type="inputText",text=output)])
            emit("send",dict(id=ident,result=result))
            emit("recv",dict(method="item/completed",params=dict(threadId=self.thread,turnId=tid,
                item=dict(type="dynamicToolCall",id=ident,tool=name,arguments=deepcopy(args),**result))))
        if idx != 1 or reason != "no_submit":
            call("s1v2_notes",dict(action="write",key="private",text=f"Notes from {idx}"),f"note-{idx}")
        if sealed:
            call("s1v2_submit_window",self.c.expected(idx),f"submit-{idx}")
        elif idx == 2 and reason == "no_submit":
            call("s1v2_submit_window",{"register":{}},f"invalid-{idx}")
        if reason == "deadline":
            emit("send",dict(id=f"interrupt-{idx}",method="turn/interrupt",params=dict(threadId=self.thread,turnId=tid)))
            emit("recv",dict(id=f"interrupt-{idx}",result={}))
        if reason not in ("deadline","provider_block"):
            emit("recv",dict(method="item/completed",params=dict(threadId=self.thread,turnId=tid,item=dict(type="agentMessage",text="Finished"))))
        emit("recv",dict(method="turn/completed",params=dict(threadId=self.thread,turn=dict(id=tid,
            status={"deadline":"interrupted","provider_block":"failed"}.get(reason,"completed"),
            error={"message":"synthetic provider block"} if reason == "provider_block" else None))))
        (self.run/"trace"/f"turn-{idx}.jsonl").write_text("".join(json.dumps(e)+"\n" for e in events))
        if reason == "provider_block": raise RuntimeError("Codex turn failed: synthetic provider block")
        return (None if reason == "deadline" else "Finished"),None


class ForfeitTests(unittest.TestCase):
    def test_all_forfeited_season_scores_zero(self):
        c = Circuit()
        for turn in range(1,49):
            c.prompt(turn)
            c.forfeit(turn,("no_submit","deadline","provider_block")[turn%3])
        score = c.score(c.receipts)
        self.assertEqual(score["total"],0)
        self.assertTrue(all(r["points"] == 0 for r in score["turns"]))

    def test_host_control_atomic_seal_notes_no_archive_and_returns(self):
        c = Circuit(); c.prompt(1)
        c.tool("s1v2_notes",dict(action="write",key="private",text="retained"))
        for turn,reason in ((2,"no_submit"),(1,"bad")):
            with self.assertRaises(ValueError): c.forfeit(turn,reason)
        with self.assertRaises(ValueError): c.tool("forfeit",dict(turn=1,reason="deadline"))
        receipt = c.forfeit(1,"no_submit")
        self.assertEqual(receipt["submitted"],{})
        self.assertEqual(c.notebook,{"private":"retained"})
        self.assertEqual(c.pending,{})
        with self.assertRaises(ValueError): c.forfeit(1,"deadline")
        with self.assertRaises(ValueError): c.documents()
        stock={"P1-L1":0}; returning=[[1,"P1-L1",1]]; quarantine=set()
        self.assertEqual(settle(stock,returning,quarantine,1,{},"orders",["P1-L1"]),({},0))
        self.assertEqual(stock,{"P1-L1":1}); self.assertEqual(returning,[]); self.assertEqual(quarantine,set())
        for turn in range(2,49): c.submission(turn,c.expected(turn))
        self.assertEqual(c.score(c.receipts)["turns"][0]["points"],0)
        altered=deepcopy(c.receipts); altered[0]["verify_accepted"]=["M05"]
        with self.assertRaises(ValueError): c.score(altered)
        altered=deepcopy(c.receipts); altered[0]["forfeit_reason"]="fake"
        with self.assertRaises(ValueError): c.score(altered)

    def run_native(self,path,outcomes):
        with patch.object(NativeFixture,"outcomes",outcomes),patch("tasks.codex_client.Client",NativeFixture):
            return run_task(path,"codex",engine_factory=fake_engine)

    def test_all_forfeit_reasons_and_post_seal_failure_replay(self):
        with TemporaryDirectory() as tmp:
            run=Path(tmp)/"run"
            score=self.run_native(run,{1:("no_submit",False),2:("no_submit",False),12:("deadline",False),28:("provider_block",False),
                30:("provider_block",True),33:("deadline",True)})
            self.assertEqual(replay(run),score)
            for t in (1,2,12,28):
                self.assertEqual(score["turns"][t-1]["points"],0)
                self.assertEqual(json.loads((run/f"receipt-{t}.json").read_text())["status"],"forfeited")
            for t in (30,33):
                self.assertEqual(json.loads((run/f"receipt-{t}.json").read_text())["status"],"sealed")
                self.assertFalse((run/"trace"/f"forfeit-{t}.json").exists())
            # Change every host-side claim and checksum together; native terminal
            # evidence must still distinguish a provider block from a deadline.
            meta=json.loads((run/"manifest.json").read_text()); meta["turns"][27]["forfeit_reason"]="deadline"
            corpus.write(run/"manifest.json",meta)
            receipt=json.loads((run/"receipt-28.json").read_text()); receipt["forfeit_reason"]="deadline"
            corpus.write(run/"receipt-28.json",receipt)
            control=json.loads((run/"trace/forfeit-28.json").read_text()); control["reason"]="deadline"
            control["receipt_sha256"]=corpus.digest(json.dumps(receipt,sort_keys=True)); corpus.write(run/"trace/forfeit-28.json",control)
            answer=json.loads((run/"trace/answer-28.json").read_text()); answer["terminal_reason"]="deadline"
            corpus.write(run/"trace/answer-28.json",answer)
            with self.assertRaisesRegex(ValueError,"Forfeit reason"): replay(run)

    def test_five_provider_blocks_fail_run(self):
        with TemporaryDirectory() as tmp:
            run=Path(tmp)/"run"
            with self.assertRaisesRegex(RuntimeError,"Provider block limit"):
                self.run_native(run,{t:("provider_block",False) for t in range(1,6)})
            meta=json.loads((run/"manifest.json").read_text())
            self.assertEqual(meta["status"],"failed"); self.assertEqual(len(meta["turns"]),5)
            self.assertFalse((run/"grade.json").exists())

    def test_replay_rejects_exec_call_and_builtin_execution(self):
        with TemporaryDirectory() as tmp:
            run=Path(tmp)/"run"; self.run_native(run,{})
            path=run/"trace/turn-1.jsonl"; original=path.read_text()
            path.write_text(original.replace("note-1","exec-injected"))
            with self.assertRaisesRegex(ValueError,"Direct tool calls"): replay(run)
            rows=[json.loads(x) for x in original.splitlines()]
            rows.insert(2,dict(direction="recv",message=dict(method="item/started",params=dict(threadId="fixture-thread",
                turnId="native-1",item=dict(type="commandExecution",id="native-command")))))
            path.write_text("".join(json.dumps(x)+"\n" for x in rows))
            with self.assertRaisesRegex(ValueError,"Unexpected native action"): replay(run)


if __name__ == "__main__": unittest.main()
