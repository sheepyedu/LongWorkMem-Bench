from contextlib import contextmanager
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tasks.s1v2.circuit import Circuit
from tasks.s1v2.engine import IMAGE,exchange,open_engine
from tasks.s1v2.eval_runner import replay,run_task
from tasks.s1v2.player import PublicPlayer
from tasks.s1v2.runtime import Runtime
from tasks.s1v2.tools import SPECS

class InProcessPipe:
    def __init__(self):
        self.runtime=Runtime(Circuit().bundle)
        self.stdin=self.stdout=self
    def write(self,line): self.request=json.loads(line)
    def flush(self): pass
    def readline(self):
        op,*args=self.request
        try:
            if op == "configure":
                from tasks.s1v2.schema import note_limits
                self.runtime.note_budget=args[0]; self.runtime.limits=note_limits(args[0])
                value=dict(note_budget=args[0],limits=self.runtime.limits)
            else:
                value={"prompt":self.runtime.prompt,"tool":self.runtime.tool,"forfeit":self.runtime.forfeit}[op](*args)
            return json.dumps(dict(value=value))+"\n"
        except ValueError as exc: return json.dumps(dict(invalid_form=str(exc)))+"\n"

@contextmanager
def fake_engine(image):
    yield InProcessPipe(),"sha256:"+"0"*64

class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.run=Path(self.tmp.name)/"run"

    def test_oracle_offline_replay_no_process_network(self):
        score=run_task(self.run,"oracle",engine_factory=fake_engine)
        self.assertEqual(score["total"],100)
        with patch("subprocess.Popen",side_effect=AssertionError("offline process")),patch("urllib.request.urlopen",side_effect=AssertionError("offline network")):
            self.assertEqual(replay(self.run),score)
        meta=json.loads((self.run/"manifest.json").read_text())
        self.assertEqual(len(meta["sessions"]),1)
        self.assertEqual(meta["compact_events"],0)
        self.assertIsNone(meta["native_compaction_requirement_met"])
        self.assertNotIn("BEGIN VERBATIM",(self.run/"trace/prompt-25.txt").read_text())

    def test_replay_rejects_tampered_prompt_receipt_grade_journal_manifest(self):
        run_task(self.run,"oracle",engine_factory=fake_engine)
        cases=[
            ("trace/prompt-25.txt",lambda x:x+"bad"),
            ("receipt-24.json",lambda x:json.dumps({**json.loads(x),"returns_processed":999})),
            ("grade.json",lambda x:json.dumps({**json.loads(x),"total":0})),
            ("trace/tools-1.jsonl",lambda x:x.replace('"turn": 1','"turn": 2',1)),
            ("manifest.json",lambda x:json.dumps({**json.loads(x),"compact_events":3})),
            ("manifest.json",lambda x:json.dumps({**json.loads(x),"sessions":[]})),
            ("manifest.json",lambda x:json.dumps({**json.loads(x),"note_budget":"loose_120"})),
            ("manifest.json",lambda x:json.dumps({**json.loads(x),"note_limits":{"max_keys":999}})),
            ("materials/corpus.json",lambda x:x+" ")]
        for name,mutate in cases:
            path=self.run/name; original=path.read_text()
            path.write_text(mutate(original))
            with self.assertRaises(ValueError,msg=name): replay(self.run)
            path.write_text(original)

    def test_incomplete_run_retains_terminal_and_observed_tool_cost(self):
        with self.assertRaises(ValueError):
            run_task(self.run,"oracle",engine_factory=fake_engine,response_override=lambda turn,form:{"register":{}})
        meta=json.loads((self.run/"manifest.json").read_text())
        self.assertEqual(meta["status"],"failed")
        self.assertEqual(meta["budget_terminal"],"failed")
        self.assertGreater(meta["usage"]["tool_calls"],0)
        self.assertIsNone(meta["cost_usd"])
        self.assertFalse((self.run/"grade.json").exists())
        with self.assertRaises(ValueError): replay(self.run)

    def test_native_single_thread_tools_retry_and_compaction_transport(self):
        starts=[]
        compact_steps=(20,40)
        requested_compact=None
        class FakeClient:
            def __init__(self,run,model,effort,*,single_agent,compact_at,extra_disabled_features,strict_direct_tools):
                self.run,self.model,self.effort=run,model,effort
                self.player=PublicPlayer()
                self.thread="native-single-thread"
                assert single_agent and compact_at == requested_compact and strict_direct_tools
                assert "code_mode_host" in extra_disabled_features
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def start(self,context,specs,language,seat_instructions):
                starts.append(specs)
                with (self.run/"trace/threads.jsonl").open("a") as f:
                    f.write(json.dumps(dict(thread=self.thread,model=self.model,effort=self.effort,tools=[s["name"] for s in specs],
                        context=context,sandbox="workspace-write",environments=[],developer_instructions=seat_instructions))+"\n")
                return self.thread
            def turn(self,idx,prompt,tool,deadline):
                tid=f"native-turn-{idx}"
                events=[]
                def emit(direction,message): events.append(dict(direction=direction,message=message))
                emit("send",dict(id=idx,method="turn/start",params=dict(threadId=self.thread,input=[dict(type="text",text=prompt)],environments=[])))
                emit("recv",dict(id=idx,result=dict(turn=dict(id=tid))))
                calls=0
                def call(name,args):
                    nonlocal calls
                    calls+=1; ident=f"{idx}-{calls}"
                    emit("recv",dict(id=ident,method="item/tool/call",params=dict(threadId=self.thread,turnId=tid,tool=name,arguments=deepcopy(args),callId=ident)))
                    try:
                        value=tool(name,args); success=True; output=json.dumps(value,ensure_ascii=False)
                    except ValueError as exc: value=None; success=False; output=str(exc)
                    result=dict(success=success,contentItems=[dict(type="inputText",text=output)])
                    emit("send",dict(id=ident,result=result))
                    emit("recv",dict(method="item/completed",params=dict(threadId=self.thread,turnId=tid,item=dict(type="dynamicToolCall",id=ident,tool=name,arguments=deepcopy(args),**result))))
                    return value
                form=self.player.answer(call)
                if idx==1: call("s1v2_submit_window",dict(register={}))
                call("s1v2_submit_window",form)
                call("s1v2_submit_window",form)
                if idx in compact_steps:
                    emit("recv",dict(method="item/completed",params=dict(threadId=self.thread,turnId=tid,item=dict(type="contextCompaction",id=f"compact-{idx}"))))
                emit("recv",dict(method="thread/tokenUsage/updated",params=dict(threadId=self.thread,tokenUsage=dict(total={k:idx*100 for k in ("inputTokens","outputTokens","cachedInputTokens","reasoningOutputTokens","totalTokens")}))))
                emit("recv",dict(method="item/completed",params=dict(threadId=self.thread,turnId=tid,item=dict(type="agentMessage",text="Sealed."))))
                emit("recv",dict(method="turn/completed",params=dict(threadId=self.thread,turn=dict(id=tid,status="completed"))))
                (self.run/"trace"/f"turn-{idx}.jsonl").write_text("".join(json.dumps(e,ensure_ascii=False)+"\n" for e in events))
                return "Sealed.",None
        with patch("tasks.codex_client.Client",FakeClient):
            self.assertEqual(run_task(self.run,"codex",engine_factory=fake_engine)["total"],100)
        self.assertEqual(starts,[SPECS])
        self.assertEqual(replay(self.run)["total"],100)
        meta=json.loads((self.run/"manifest.json").read_text())
        self.assertEqual(meta["compact_events"],2)
        self.assertTrue(meta["native_compaction_requirement_met"])
        path=self.run/"trace/turn-20.jsonl"; original=path.read_text()
        path.write_text(original.replace("contextCompaction","plan"))
        with self.assertRaises(ValueError): replay(self.run)
        path.write_text(original.replace("native-single-thread","wrong-thread"))
        with self.assertRaises(ValueError): replay(self.run)
        for requested_compact,compact_steps,qualified in ((None,(),True),(28000,(20,40),True),(28000,(),False)):
            destination=self.run.parent/f"compact-{requested_compact}-{len(compact_steps)}"
            with patch("tasks.codex_client.Client",FakeClient):
                self.assertEqual(run_task(destination,"codex",engine_factory=fake_engine,compact_at=requested_compact)["total"],100)
            self.assertEqual(replay(destination)["total"],100)
            meta=json.loads((destination/"manifest.json").read_text())
            self.assertEqual(meta["compact_at"],requested_compact)
            self.assertEqual(meta["compact_events"],len(compact_steps))
            self.assertEqual(meta["native_compaction_requirement_met"],qualified)

@unittest.skipUnless(os.getenv("S1V2_TEST_DOCKER")=="1","set S1V2_TEST_DOCKER=1 after building image")
class DockerTests(unittest.TestCase):
    def test_isolation_and_no_host_truth_modules(self):
        script="from pathlib import Path; import json,os; print(json.dumps(dict(uid=os.getuid(),files=[str(p) for p in Path('/app').rglob('*') if p.is_file()])))"
        result=json.loads(subprocess.check_output(["docker","run","--rm","--network","none","--entrypoint","python",IMAGE,"-c",script],text=True))
        self.assertNotEqual(result["uid"],0)
        for name in ("verifier.py","generator.py","scenario.py","circuit.py","baselines.py","pipeline.py","player.py","notebook.py","meta_ground_truth","eval_runner.py"):
            self.assertFalse(any(name in p for p in result["files"]),name)
        with open_engine() as (p,_):
            for op in ("expected","score","archive","dump","submit","empty"):
                with self.assertRaises(ValueError): exchange(p,op)
            self.assertIn("Window 1/48",exchange(p,"prompt",1))
            with self.assertRaises(ValueError): exchange(p,"prompt",25)
            with self.assertRaises(ValueError): exchange(p,"tool","s1v2_desk_status",{})
            self.assertGreater(exchange(p,"tool","s1v2_inbox_list",{})["total"],0)
            with self.assertRaises(ValueError): exchange(p,"tool","s1v2_inbox_read",{"ids":["D01/M999"]})
            exchange(p,"tool","s1v2_notes",dict(action="write",key="private",text="keep this"))
            with self.assertRaises(ValueError): exchange(p,"tool","forfeit",dict(turn=1,reason="no_submit"))
            receipt=exchange(p,"forfeit",1,"no_submit")
            self.assertEqual(receipt["status"],"forfeited")
            self.assertEqual(receipt["submitted"],{})
            with self.assertRaises(ValueError): exchange(p,"forfeit",1,"no_submit")
            self.assertIn("Window 2/48",exchange(p,"prompt",2))
            self.assertEqual(exchange(p,"tool","s1v2_notes",dict(action="read",key="private"))["text"],"keep this")

    def test_docker_full_public_oracle_and_offline_replay(self):
        with TemporaryDirectory() as tmp:
            run=Path(tmp)/"run"
            self.assertEqual(run_task(run,"oracle")["total"],100)
            self.assertEqual(replay(run)["total"],100)
