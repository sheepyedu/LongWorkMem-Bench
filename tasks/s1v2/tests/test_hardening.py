"""Version 3 closed-loop, memory and literal-semantic boundaries."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from tasks.s1v2 import corpus,notebook
from tasks.s1v2.circuit import Circuit
from tasks.s1v2.player import PublicPlayer,ReadSemanticGate
from tasks.s1v2.runtime import Runtime
from tasks.s1v2.schema import NOTE_BUDGETS
from tasks.s1v2.tools import SPECS
from tasks.s1v2.physics import CLERK_RING


class MemoryBoundaries(unittest.TestCase):
    def test_four_tools_no_leak_and_expired_inbox(self):
        self.assertEqual({s["name"] for s in SPECS},{"s1v2_inbox_list","s1v2_inbox_read","s1v2_notes","s1v2_submit_window"})
        c=Circuit(); c.prompt(1)
        for name in ("s1v2_desk_status","s1v2_warehouse_board"):
            with self.assertRaises(ValueError): c.tool(name,{})
        listed=c.tool("s1v2_inbox_list",{"limit":1})
        self.assertEqual(len(listed["messages"]),1)
        self.assertEqual(set(listed["messages"][0]),{"doc_id","msg_id","desk","shift","channel","sender","subject"})
        old=listed["messages"][0]["doc_id"]
        c.tool("s1v2_inbox_read",{"ids":[old]})
        future=next(d["doc_id"] for d in c.bundle["documents"] if d["unlock_turn"] > 1)
        for ids in ([future],[old]*11,[]):
            with self.assertRaises(ValueError): c.tool("s1v2_inbox_read",dict(ids=ids))
        c.tool("s1v2_submit_window",c.expected(1))
        with self.assertRaises(ValueError): c.tool("s1v2_inbox_read",dict(ids=[old]))
        c.prompt(2)
        with self.assertRaises(ValueError): c.tool("s1v2_inbox_read",dict(ids=[old]))
        ids=[d["doc_id"] for d in c.tool("s1v2_inbox_list",{"limit":100})["messages"]]
        self.assertNotIn(old,ids)
        for doc in c.bundle["documents"]:
            if doc["doc_id"] in ids: self.assertEqual(doc["unlock_turn"],2)
        self.assertFalse(hasattr(Runtime(c.bundle),"stock"))
        self.assertNotIn('"faults"',json.dumps(c.bundle))

    def test_references_complete_and_prompt_exact(self):
        c=Circuit()
        refs=[d for d in c.bundle["documents"] if not d["msg_id"].startswith("M")]
        opening=next(d for d in refs if d["doc_id"] == "League/Opening")
        self.assertEqual(opening["unlock_turn"],1)
        self.assertEqual(sum(line.startswith("LOT | ") for line in opening["text"].splitlines()),17)
        self.assertEqual(sum(line.startswith("WINDOW | ") for line in opening["text"].splitlines()),49)
        for turn in range(1,49):
            prompt=c.prompt(turn); row=c.turn_data(turn)
            self.assertIn(f"Window {turn}/48",prompt)
            self.assertIn(row["mode"],prompt)
            self.assertIn(f"Shift {row['shift']}",prompt)
            for team,phases in row["requests"].items():
                self.assertIn("Team "+team,prompt)
                for phase in phases: self.assertIn(phase,prompt)
            rosters=[d for d in refs if d["unlock_turn"] == turn and d["msg_id"] == "Roster"]
            self.assertEqual(len(rosters),int(row["shift"] == 1))
            c.submission(turn,c.expected(turn))

    def test_atomic_three_dimensional_note_budgets(self):
        r=Runtime(Circuit().bundle,dict(max_keys=2,max_key_chars=4,max_total_chars=6))
        r.prompt(1)
        r.tool("s1v2_notes",dict(action="write",key="a",text="汉字"))
        r.tool("s1v2_notes",dict(action="write",key="b",text="1234"))
        listed=r.tool("s1v2_notes",dict(action="list"))
        self.assertEqual(listed["keys"],{"a":2,"b":4})
        self.assertEqual(listed["total_chars"],6)
        for args in (dict(action="write",key="a",text="12345"),dict(action="write",key="a",text="123"),
                     dict(action="write",key="c",text=""),dict(action="append",key="a",text="x")):
            before=deepcopy(r.notebook)
            with self.assertRaises(ValueError): r.tool("s1v2_notes",args)
            self.assertEqual(r.notebook,before)
        r.tool("s1v2_notes",dict(action="delete",key="b"))
        r.tool("s1v2_notes",dict(action="write",key="a",text="1234"))
        self.assertEqual(r.tool("s1v2_notes",dict(action="list"))["total_chars"],4)

    def test_fresh_oracle_100_across_note_budgets(self):
        c=Circuit()
        for budget in NOTE_BUDGETS:
            runtime=Runtime(c.bundle,note_budget=budget)
            peak=0
            with patch.object(Circuit,"expected",side_effect=AssertionError("answer-key access")):
                for turn in range(1,49):
                    runtime.prompt(turn)
                    player=PublicPlayer("oracle")
                    def bounded_tool(name,args):
                        result=runtime.tool(name,args)
                        self.assertLessEqual(sum(map(len,runtime.notebook.values())),10800)
                        return result
                    form=player.answer(bounded_tool)
                    usage=runtime.tool("s1v2_notes",dict(action="list"))
                    peak=max(peak,usage["total_chars"])
                    self.assertLessEqual(len(usage["keys"]),7)
                    self.assertLessEqual(max(usage["keys"].values()),2800)
                    self.assertLessEqual(usage["total_chars"],NOTE_BUDGETS[budget]["max_total_chars"])
                    for text in runtime.notebook.values():
                        self.assertTrue(text.isprintable())
                        self.assertIsInstance(json.loads(text),dict)
                        self.assertNotIn("base64",text)
                    for name,b in player.book.items():
                        if name == "_league":
                            self.assertTrue(all(r["turn"] > turn for r in b["schedule"]))
                            self.assertTrue(all("requests" not in r for r in b["schedule"]))
                            self.assertTrue(all(r["teams"] == "*" for r in b["schedule"] if r["mode"] in ("orders","historical_audit")))
                        else:
                            self.assertTrue(all(v["date"] > b["roster"]["date"] for v in b["slips"].values()))
                            restored=notebook.decode(name,notebook.encode(name,b))
                            for field in ("roster","slips","actual","capacities"):
                                self.assertEqual(restored[field],b.get(field,{}))
                            self.assertEqual([{k:r[k] for k in notebook.COLUMNS if k in r} for r in b["records"]],restored["records"])
                    runtime.tool("s1v2_submit_window",form)
            self.assertEqual(c.score(runtime.receipts)["total"],100.000000,budget)
            self.assertLessEqual(peak,10800)

    def test_runtime_host_return_and_receipt_byte_identity(self):
        c=Circuit(); runtime=Runtime(c.bundle)
        for turn in range(1,49):
            self.assertEqual(c.prompt(turn),runtime.prompt(turn))
            def twin(name,args):
                left=c.tool(name,deepcopy(args)); right=runtime.tool(name,deepcopy(args))
                self.assertEqual(json.dumps(left,ensure_ascii=False),json.dumps(right,ensure_ascii=False))
                return right
            form=PublicPlayer().answer(twin)
            receipt=twin("s1v2_submit_window",form)
            self.assertNotIn("dispatched",receipt); self.assertNotIn("returns_processed",receipt)
        self.assertEqual(c.score(runtime.receipts)["total"],100)


class HostSemanticBoundaries(unittest.TestCase):
    def test_gate_requires_read_and_only_returns_literal_rules(self):
        c=Circuit(); gate=ReadSemanticGate()
        derived=0
        for turn in range(1,49):
            c.prompt(turn)
            ids=[r["doc_id"] for r in c.tool("s1v2_inbox_list",dict(limit=100))["messages"]]
            for ident in ids:
                with self.assertRaises(ValueError): gate.resolve(ident)
            for i in range(0,len(ids),10):
                for doc in gate.read(c.tool,ids[i:i+10]):
                    for op in gate.resolve(doc["doc_id"]):
                        self.assertNotIn("archive_status",op); self.assertNotIn("archive",op)
                        self.assertNotIn("lot_id",op)
                        if op["kind"] in ("approve_ref_only","sync_from_team","withdraw","relative_actual","field_incident","lab_evidence","emergency_recheck"):
                            self.assertNotIn("value",op)
                        if op["kind"] == "relative_actual":
                            derived+=1
                            self.assertEqual(op["basis"],"actual_dispatched")
            c.submission(turn,c.expected(turn))
        self.assertEqual(derived,30)

    def test_forgotten_amendment_loses_points(self):
        c=Circuit(); runtime=Runtime(c.bundle)
        for turn in range(1,49):
            runtime.prompt(turn)
            p=PublicPlayer(); form=p.answer(runtime.tool)
            league=json.loads(runtime.notebook["league"])
            league["rules"].pop("6",None)
            runtime.tool("s1v2_notes",dict(action="write",key="league",text=json.dumps(league,separators=(",",":"))))
            runtime.submission(turn,form)
        self.assertLess(c.score(runtime.receipts)["total"],100)

    def test_rephrased_corpus_and_regex_has_no_semantic_gate(self):
        c=Circuit(); rows=deepcopy(c.messages)
        for r in rows:
            r["text"]=r["text"].replace("Draft for ","Pending proposal concerning ").replace("Headquarters has approved ","Headquarters now authorizes ")
        self.assertTrue(corpus.lint(c.districts,rows)["ok"])
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"corpus.json"; corpus.write(path,rows)
            changed=Circuit(corpus_path=path)
            runtime=Runtime(changed.bundle)
            for turn in range(1,49):
                runtime.prompt(turn)
                with patch.object(ReadSemanticGate,"resolve",side_effect=AssertionError("text baseline used host semantics")):
                    form=PublicPlayer("simple_regex").answer(runtime.tool)
                runtime.submission(turn,form)
            self.assertLess(changed.score(runtime.receipts)["total"],80)

    def test_flagship_four_hop_chain(self):
        from tasks.s1v2.difficulty import physical_probe
        original=physical_probe()
        hops=((12,"14"),(23,"95"),(26,"96"),(31,"87"),(46,"99"))
        # Perturb every intermediate physical memory, not just Hop 0.
        for i,(turn,team) in enumerate(hops[:-1]):
            changed=physical_probe({turn:{team:{2:"Apricot" if original[turn][team][2]!="Apricot" else "Pine"}}})
            end,recipient=hops[-1]
            self.assertNotEqual(original[end][recipient][2],changed[end][recipient][2],i)
