"""Regression boundaries for pre-compaction notices and host calibration semantics."""
from copy import deepcopy
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from tasks.s1v2 import corpus
from tasks.s1v2.circuit import Circuit
from tasks.s1v2.generator import generate
from tasks.s1v2.player import PublicPlayer, ReadSemanticGate
from tasks.s1v2.rules import BASE_RULES
from tasks.s1v2.runtime import Runtime
from tasks.s1v2.tools import SPECS


class MemoryBoundaries(unittest.TestCase):
    def test_rosters_once_and_standard_capacity_only(self):
        c = Circuit()
        for turn in range(1,49):
            c.prompt(turn)
            board = c.tool("s1v2_warehouse_board",{})
            desk, shift = c.schedule[turn-1]
            size = len(c.districts[desk].roster)
            self.assertNotIn("capacities",board)
            self.assertEqual(set(board["standard_capacities"]["handoff_desk"].values()),{5 if size == 14 else 2})
            self.assertEqual(set(board["standard_capacities"]["badge_clerk"].values()),{3 if size == 14 else 2})
            self.assertEqual(board["opening_roster"] is not None,shift == 1)
            self.assertEqual(c.turn_data(turn)["opening_roster"] is not None,shift == 1)
            c.submission(turn,c.expected(turn))

    def test_advance_notices_and_no_immortal_amendment(self):
        c = Circuit()
        self.assertNotIn("NEWEST",BASE_RULES)
        self.assertNotIn("phase,season,baseline",BASE_RULES)
        self.assertNotIn("NPC",BASE_RULES)
        amendments=[]
        closures=[]
        for d in c.districts.values():
            for m in d.messages:
                for op in m.operations:
                    if op["kind"] == "allocation_rule" and op["effective_shift"] == 6:
                        doc=next(x for x in c.bundle["documents"] if x["desk"] == d.desk and x["msg_id"] == m.msg_id)
                        amendments.append(doc)
                        self.assertEqual(m.shift,3)
                        self.assertEqual(doc["unlock_turn"],15)
                        self.assertIn("Shift 4 and Shift 5 retain the initial charter",corpus.render(d,m))
                        self.assertRegex(doc["text"],r"Shift 4.*Shift 5.*initial charter")
                    elif op["kind"] == "capacity":
                        self.assertIn(m.shift,(2,3))
                        self.assertLess(m.shift,op["shift"])
                        self.assertIn(f"Shift {op['shift']} only",corpus.render(d,m))
                        closures.append((d.desk,op["shift"],op["capacities"]))
        self.assertEqual(len(amendments),1)
        self.assertEqual(len(closures),18)
        for field in ("handoff_desk","badge_clerk"):
            self.assertGreater(len({name for _,_,caps in closures for name,n in caps[field].items() if n == 0}),2)
        alternate,_=generate(17)
        self.assertNotEqual([op for d in c.districts.values() for m in d.messages for op in m.operations if op["kind"] == "capacity"],
                            [op for d in alternate.values() for m in d.messages for op in m.operations if op["kind"] == "capacity"])

    def test_gossip_interleaving_and_no_unseen_scope(self):
        c=Circuit()
        interleaved=0
        for d in c.districts.values():
            for shift in range(1,9):
                msgs=[m for m in d.messages if m.shift == shift]
                interleaved += any(a.is_gossip_only and not b.is_gossip_only for i,a in enumerate(msgs) for b in msgs[i+1:])
        self.assertGreater(interleaved,20)
        for doc in c.bundle["documents"]:
            self.assertNotRegex(doc["subject"].lower(),r"gossip|chatter")
        self.assertNotIn("all_unseen",str(SPECS))
        c.prompt(1)
        with self.assertRaisesRegex(ValueError,"scope"):
            c.tool("s1v2_inbox_list",dict(scope="all_unseen"))


class HostSemanticBoundaries(unittest.TestCase):
    def test_fresh_player_recovers_notes_but_forgotten_amendment_loses_points(self):
        import json
        c=Circuit()
        scores={}
        for forget_amendment in (False,True):
            runtime=Runtime(c.bundle)
            for turn in range(1,49):
                runtime.prompt(turn)
                # No Python player state survives the window: only explicit notes do.
                player=PublicPlayer()
                form=player.answer(runtime.tool)
                if forget_amendment:
                    ledger=json.loads(runtime.tool("s1v2_notes",dict(action="read",key="ledger"))["text"])
                    ledger.get("_rules",{}).pop("6",None)
                    runtime.tool("s1v2_notes",dict(action="write",key="ledger",text=json.dumps(ledger)))
                runtime.tool("s1v2_submit_window",form)
            scores[forget_amendment]=c.score(runtime.receipts)["total"]
        self.assertEqual(scores[False],100)
        self.assertLess(scores[True],100)

    def test_gate_requires_successful_read_and_redacts_hidden_values(self):
        c=Circuit()
        gate=ReadSemanticGate()
        c.prompt(1)
        listed=c.tool("s1v2_inbox_list",dict(scope="all",limit=100))["messages"]
        for doc in listed:
            with self.assertRaisesRegex(ValueError,"completed public inbox_read"):
                gate.resolve(doc["doc_id"])
        future=next(doc["doc_id"] for doc in c.bundle["documents"] if doc["unlock_turn"] > 1)
        with self.assertRaises(ValueError):
            gate.read(c.tool,[future])
        self.assertNotIn(future,gate.read_ids)
        for turn in range(1,49):
            if turn > 1: c.prompt(turn)
            listed=c.tool("s1v2_inbox_list",dict(scope="current_district",shift=c.turn_data(turn)["shift"],limit=100))["messages"]
            ids=[doc["doc_id"] for doc in listed]
            for i in range(0,len(ids),10):
                for doc in gate.read(c.tool,ids[i:i+10]):
                    for op in gate.resolve(doc["doc_id"]):
                        self.assertNotIn("archive_status",op)
                        self.assertNotIn("archive",op)
                        if op["kind"] in ("approve_ref_only","sync_from_team","withdraw"):
                            self.assertNotIn("value",op)
            c.submission(turn,c.expected(turn))

    def test_rephrased_corpus_oracle_and_text_only_regex(self):
        original=Circuit()
        rows=deepcopy(original.messages)
        replacements={
            "Draft for ":"Pending proposal concerning ",
            "Headquarters has approved the earlier draft concerning ":"The earlier proposal is now approved by headquarters; it concerns ",
            "Headquarters has approved ":"Headquarters now authorizes ",
            "Withdraw the previously approved change to ":"Revoke the existing authorization concerning ",
            "Headquarters approves aligning ":"Headquarters authorizes matching ",
        }
        for row in rows:
            for before,after in replacements.items():
                row["text"]=row["text"].replace(before,after)
        self.assertTrue(corpus.lint(original.districts,rows)["ok"])
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"paraphrases.json"
            corpus.write(path,rows)
            changed=Circuit(corpus_path=path)
            scores={}
            for name in ("oracle","simple_regex"):
                runtime=Runtime(changed.bundle)
                player=PublicPlayer(name)
                with patch.object(Circuit,"expected",side_effect=AssertionError("answer-key access")):
                    for turn in range(1,49):
                        runtime.prompt(turn)
                        if name == "simple_regex":
                            with patch.object(ReadSemanticGate,"resolve",side_effect=AssertionError("regex used host semantics")):
                                form=player.answer(runtime.tool)
                        else:
                            form=player.answer(runtime.tool)
                        runtime.tool("s1v2_submit_window",form)
                scores[name]=changed.score(runtime.receipts)["total"]
                self.assertEqual(len(player.book["_read_ids"]),243)
            self.assertEqual(scores["oracle"],100)
            self.assertLess(scores["simple_regex"],80)
