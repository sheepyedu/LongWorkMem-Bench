"""3.1 causal, scoring, execution-fence and host-forfeit regression probes."""
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from threading import Thread, Timer
import time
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
        targets = dict(HARMONIC="P4-L1", REGULATOR="F4-L3", STABILITY="P1-L1")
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
                    matches = {l["lot_id"] for l in c.bundle["lots"] if all(
                        l[k[:-4]]>=v if k.endswith("_min") else l[k[:-4]]<=v if k.endswith("_max") else l[k]==v
                        for k,v in f.items())}
                    self.assertGreaterEqual(len(matches), 3)
                    self.assertGreaterEqual(len({l.split("-")[0] for l in matches}), 2)
                    field = fields[op["case"]]
                    turn = c.schedule.index((d.desk, m.shift)) + 1
                    groups = [{v[4] for t in s["teams"] if (v := states[turn-1][s["desk"]]["actual"][s["phase"]].get(t))}
                              for s in field["sources"]]
                    candidates = set.intersection(*groups) if field["relation"] == "intersection" else set.union(*groups)
                    self.assertGreaterEqual(len(candidates),3)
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
                    if op.get("case") in ("REGULATOR", "STABILITY") and op["kind"] != "emergency_recheck":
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
            self.assertTrue(all(l["available"]>0 for l in c.bundle["lots"] if l["kit"]==kit))
            sequence = [v[4] for t, f in enumerate(forms, 1) if c.turn_data(t)["mode"] == "orders"
                        for row in f["orders"].values() for v in row.values() if v[0] == kit]
            self.assertTrue(all(kit+"-L"+str(i) in sequence for i in (1,2,3)))
            lot=kit+("-L2" if kit=="P1" else "-L1")  # P1-L1 is now the exposed STABILITY lot.
            zero = next(i for i, s in enumerate(states) if s["_league"]["stock"][lot] == 0)
            returned = next(i for i in range(zero+1,len(states)) if states[i]["_league"]["stock"][lot] > 0)
            self.assertTrue(any(v[4] == lot for t,f in enumerate(forms,1) if t > returned+1
                and c.turn_data(t)["mode"] == "orders" for row in f["orders"].values() for v in row.values()))
        for turn, f in enumerate(forms, 1):
            c.submission(turn, f)
        score = c.score(c.receipts)
        self.assertEqual(score["total"], 100)
        self.assertTrue(all(r["failed_fulfillments"] == 0 for r in score["turns"]))
        self.assertEqual([score[k] for k in ("shipment_points","historical_points","registration_points","forensics_points","verify_points")], [64,14,4,6,12])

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
            self.assertAlmostEqual(r["hits"],r["units"]-(.4 if shift==8 else 1))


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
                    self.assertFalse(any("model_catalog_json=" in arg for arg in argv))
                    self.assertFalse(any("tools.experimental_request_user_input" in arg for arg in argv))

    def test_direct_catalog_preserves_cached_card_and_isolates_source(self):
        card = dict(slug="gpt-6.1-terra", tool_mode="code_mode_only", node_repl_disabled=False,
            supports_search_tool=True, base_instructions="Original model instructions.", context_window=500000)
        for cache in (None, {"models":[]}, {"models":[{"slug":"another-model"}, card]}):
            with self.subTest(cache=cache), TemporaryDirectory() as tmp:
                root = Path(tmp); source = root / "source"; source.mkdir()
                (root / "trace").mkdir()
                cache_path = source / "models_cache.json"
                if cache is not None:
                    cache_path.write_text(json.dumps(cache))
                proc = Mock(); proc.stdin = io.StringIO(); proc.stdout = io.StringIO()
                with patch.dict(os.environ, {"CODEX_HOME":str(source)}), \
                     patch("tasks.codex_client.subprocess.Popen", return_value=proc) as popen, \
                     patch.object(Client, "rpc", return_value={}):
                    with Client(root, model="gpt-6.1-terra", strict_direct_tools=True):
                        argv = popen.call_args.args[0]
                        setting, = [arg for arg in argv if arg.startswith("model_catalog_json=")]
                        catalog_path = Path(json.loads(setting.split("=",1)[1]))
                        self.assertEqual(catalog_path.parent, Path(popen.call_args.kwargs["env"]["CODEX_HOME"]))
                        patched, = json.loads(catalog_path.read_text())["models"]
                        self.assertEqual(patched["slug"], "gpt-6.1-terra")
                        self.assertEqual(patched["tool_mode"], "direct")
                        self.assertTrue(patched["node_repl_disabled"])
                        self.assertFalse(patched["supports_search_tool"])
                        if cache and card in cache["models"]:
                            self.assertEqual(patched["base_instructions"], card["base_instructions"])
                            self.assertEqual(patched["context_window"], card["context_window"])
                        else:
                            self.assertIsNone(patched["base_instructions"])
                            self.assertEqual(patched["model_messages"]["instructions_template"], "")
                        self.assertNotIn("Use the four published court tools.", catalog_path.read_text())
                    self.assertFalse(catalog_path.exists())
                if cache is not None:
                    self.assertEqual(json.loads(cache_path.read_text()), cache)
                else:
                    self.assertFalse(cache_path.exists())


@unittest.skipUnless(shutil.which("codex"), "Codex executable unavailable")
class NativeWireTests(unittest.TestCase):
    def test_strict_direct_tools_round_trip(self):
        # Reproduce the cached Terra capabilities without depending on operator
        # login, local model-cache contents, or live provider model discovery.
        card = dict(slug="gpt-6.1-terra", display_name="Terra fixture", description="",
            default_reasoning_level="medium", supported_reasoning_levels=[],
            shell_type="unified_exec", visibility="list", supported_in_api=True, priority=0,
            base_instructions="Local protocol fixture.", support_verbosity=False,
            truncation_policy=dict(mode="tokens", limit=10000), input_modalities=["text"],
            tool_mode="code_mode_only", node_repl_disabled=False, supports_search_tool=True,
            use_responses_lite=True, apply_patch_tool_type="freeform", multi_agent_version="v2",
            experimental_supported_tools=["request_user_input_async", "clock"])
        with TemporaryDirectory() as source, patch.dict(os.environ, {"CODEX_HOME":source}):
            (Path(source) / "models_cache.json").write_text(json.dumps({"models":[card]}))
            self.check_round_trip()

    def test_strict_direct_tools_without_cached_model(self):
        with TemporaryDirectory() as source, patch.dict(os.environ, {"CODEX_HOME":source}):
            self.check_round_trip()
            (Path(source) / "models_cache.json").write_text(json.dumps({"models":[{"slug":"another-model"}]}))
            self.check_round_trip()

    def check_round_trip(self):
        """Inspect real app-server wire traffic, without a provider or login."""
        requests = []

        class Provider(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append((self.path, request))
                if len(requests) == 1:
                    item = dict(type="function_call", id="fc_inbox", call_id="call_inbox",
                        namespace="functions", name="s1v2_inbox_list", arguments="{}", status="completed")
                else:
                    item = dict(type="message", id="msg_done", role="assistant", status="completed",
                        content=[dict(type="output_text", text="Inbox received.", annotations=[])])
                response = dict(id=f"resp_{len(requests)}", object="response", status="completed",
                    model="gpt-6.1-terra", output=[item],
                    usage=dict(input_tokens=10, output_tokens=3, total_tokens=13))
                events = [
                    ("response.created", dict(response={**response, "status":"in_progress", "output":[]})),
                    ("response.output_item.added", dict(output_index=0, item=item)),
                    ("response.output_item.done", dict(output_index=0, item=item)),
                    ("response.completed", dict(response=response)),
                ]
                body = "".join("event: " + kind + "\ndata: " + json.dumps(
                    dict(type=kind, sequence_number=i, **fields)) + "\n\n"
                    for i, (kind, fields) in enumerate(events)).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        with ThreadingHTTPServer(("127.0.0.1", 0), Provider) as server:
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                with TemporaryDirectory() as tmp, patch.dict(os.environ, {
                    "OPENAI_API_KEY":"offline-fixture", "NO_PROXY":"127.0.0.1", "no_proxy":"127.0.0.1",
                }):
                    run = Path(tmp); (run / "trace").mkdir()
                    tool_result = {"messages":[{"id":"offline-roster", "subject":"Opening roster"}]}
                    tool = Mock(return_value=tool_result)
                    try:
                        with Client(run, model="gpt-6.1-terra", effort="medium",
                            provider_url=f"http://127.0.0.1:{server.server_port}/v1", single_agent=True,
                            compact_at=28000, extra_disabled_features=DISABLED_FEATURES, strict_direct_tools=True) as client:
                            # Bound broken protocol/transport cases as well as slow turns.
                            watchdog = Timer(30, client.p.kill)
                            watchdog.start()
                            try:
                                client.start(RULES, SPECS, language="en", seat_instructions=SIMULATION_NOTICE)
                                answer, _ = client.turn(1, "Read the opening inbox.", tool, deadline=time.monotonic()+15)
                            finally:
                                watchdog.cancel()
                                watchdog.join()
                    except Exception as exc:
                        exc.add_note((run / "trace/codex.stderr").read_text())
                        raise
                    self.assertNotIn("code-mode host is disabled", (run / "trace/codex.stderr").read_text())
                    self.assertEqual(len(requests), 2)
                    for path, request in requests:
                        self.assertEqual(path, "/v1/responses")
                        self.assertIn("tools", request.keys())
                        self.assertCountEqual([(t["type"], t.get("name")) for t in request["tools"]],
                            [("function", name) for name in (
                                "s1v2_inbox_list", "s1v2_inbox_read", "s1v2_notes", "s1v2_submit_window")])
                    tool.assert_called_once_with("s1v2_inbox_list", {})
                    self.assertEqual(answer, "Inbox received.")
                    outputs = [item for item in requests[1][1]["input"] if item["type"] == "function_call_output"]
                    self.assertEqual(len(outputs), 1)
                    self.assertEqual(outputs[0]["call_id"], "call_inbox")
                    self.assertIn("offline-roster", json.dumps(outputs[0]["output"]))
                    messages = [json.loads(line)["message"] for line in (run / "trace/turn-1.jsonl").read_text().splitlines()]
                    calls = [msg for msg in messages if msg.get("method") == "item/tool/call"]
                    self.assertEqual(len(calls), 1)
                    self.assertEqual(calls[0]["params"]["tool"], "s1v2_inbox_list")
                    self.assertFalse(calls[0]["params"]["callId"].startswith("exec-"))
                    reply = next(msg["result"] for msg in messages
                        if msg.get("id") == calls[0]["id"] and "result" in msg)
                    self.assertTrue(reply["success"])
                    self.assertEqual(json.loads(reply["contentItems"][0]["text"]), tool_result)
            finally:
                server.shutdown()
                worker.join()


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
