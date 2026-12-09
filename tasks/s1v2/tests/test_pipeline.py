from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from tasks.s1v2 import corpus,pipeline
from tasks.s1v2.circuit import Circuit
from tasks.s1v2.extraction_schema import validate
from tasks.s1v2.generator import generate

class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.c=Circuit()
        pipeline.export_workspaces(self.root)
        self.meta=json.loads((self.root/"meta_ground_truth.json").read_text())

    def extraction(self,keys=None):
        return dict(messages=[dict(desk=r["desk"],msg_id=r["msg_id"],operations=r["operations"],reviewer_ambiguous_flag=False)
            for r in self.meta["messages"] if keys is None or (r["desk"],r["msg_id"]) in keys])

    def test_four_balanced_shards_merge_and_blind_redaction(self):
        paths=[self.root/f"translate_{p}.json" for p in pipeline.PARTS]
        keys=[]
        for part,path in zip(pipeline.PARTS,paths):
            self.assertTrue(pipeline.lint_shard(part,path)["ok"])
            rows=json.loads(path.read_text())["messages"]
            self.assertEqual(len(rows),len(pipeline.shards(self.c.districts)[part]))
            keys += [(r["desk"],r["msg_id"]) for r in rows]
            for row in rows:
                if row["is_gossip_only"]:
                    self.assertEqual(row["operations"],[])
                    self.assertTrue(row["gossip_plan"]["boundary"])
        self.assertEqual(len(keys),len(set(keys)))
        out=self.root/"corpus.json"
        self.assertTrue(pipeline.merge_and_lint(paths,out)["ok"])
        blind=self.root/"blind"
        pipeline.export_blind_packets(out,blind)
        forbidden={"archive_status","cmd_id","is_gossip_only","mixed_gossip","gossip_plan","gossip_beat","reference_context","answers","operations"}
        def walk(v):
            if isinstance(v,dict):
                for k,x in v.items():
                    # Schema/instructions describe operations; actual public rows never contain them.
                    if k not in ("extraction_schema","instructions"):
                        self.assertNotIn(k,forbidden); walk(x)
            elif isinstance(v,list):
                for x in v: walk(x)
        for i,d in enumerate(self.c.districts.values(),1):
            name,n=f"d{i:02}",len(d.messages)
            packet=json.loads((blind/f"blind_{name}.json").read_text())
            walk(packet)
            self.assertEqual(len(packet["target_messages"]),n)
            self.assertTrue(packet["public_context"])
            self.assertEqual({r["desk"] for r in packet["target_messages"]},{packet["district"]})
            self.assertTrue(any(r["doc_id"] == "League/Opening" for r in packet["public_context"]))
        schema=(blind/"validate_extraction_schema.py").read_text()
        self.assertNotIn("tasks.",schema)
        self.assertNotIn("M01",schema)
        self.assertNotIn("archive_status",schema)
        corpus.write(blind/"answer.json",self.extraction())
        subprocess.run([sys.executable,str(blind/"validate_extraction_schema.py"),str(blind/"answer.json")],check=True,capture_output=True)

    def test_blind_diff_enforces_pure_gossip_and_missing_scope(self):
        path=self.root/"answer.json"
        rows=self.extraction()
        corpus.write(path,rows)
        self.assertTrue(pipeline.diff_blind_audit(self.root/"meta_ground_truth.json",path)["ok"])
        for mutation in ("gossip","ambiguous","missing","duplicate","value"):
            value=deepcopy(rows)
            gossip=next(r for r in value["messages"] if not r["operations"])
            if mutation=="gossip": gossip["operations"]=deepcopy(next(r["operations"] for r in value["messages"] if r["operations"]))
            elif mutation=="ambiguous": gossip["reviewer_ambiguous_flag"]=True
            elif mutation=="missing": value["messages"].pop()
            elif mutation=="duplicate": value["messages"].append(value["messages"][0])
            else: next(op for r in value["messages"] for op in r["operations"] if op["kind"]=="draft")["value"]="wrong"
            corpus.write(path,value)
            self.assertFalse(pipeline.diff_blind_audit(self.root/"meta_ground_truth.json",path)["ok"])
        keys={(r["desk"],r["msg_id"]) for r in self.meta["messages"] if r["desk"] == "District 01"}
        corpus.write(path,self.extraction(keys))
        self.assertTrue(pipeline.diff_blind_audit(self.root/"meta_ground_truth.json",path)["ok"])
        self.assertFalse(pipeline.diff_blind_audit(self.root/"meta_ground_truth.json",[path,path])["ok"])
        missing=self.extraction(keys); missing["messages"].pop()
        corpus.write(path,missing)
        self.assertFalse(pipeline.diff_blind_audit(self.root/"meta_ground_truth.json",path)["ok"])

    def test_six_district_extractions_require_full_unique_coverage(self):
        paths=[]
        for i in range(1,7):
            name=f"District {i:02}"
            keys={(r["desk"],r["msg_id"]) for r in self.meta["messages"] if r["desk"] == name}
            path=self.root/f"extracted_d{i:02}.json"
            corpus.write(path,self.extraction(keys)); paths.append(path)
        report=pipeline.diff_blind_audit(self.root/"meta_ground_truth.json",paths)
        self.assertTrue(report["ok"]); self.assertEqual(len(report["passed"]),312)
        self.assertFalse(pipeline.diff_blind_audit(self.root/"meta_ground_truth.json",paths[:-1])["ok"])
        self.assertFalse(pipeline.diff_blind_audit(self.root/"meta_ground_truth.json",paths+[paths[0]])["ok"])

    def test_multihop_extracts_literal_parameters_not_simulated_answers(self):
        value=self.extraction()
        count=0
        for row in value["messages"]:
            for op in row["operations"]:
                if op["kind"] in ("relative_actual","field_incident","lab_evidence","emergency_recheck"):
                    self.assertNotIn("value",op); self.assertNotIn("lot_id",op); count+=1
        self.assertEqual(count,39)
        validate(value)
        op=next(op for row in value["messages"] for op in row["operations"] if op["kind"] == "relative_actual")
        op["value"]="Fir"
        with self.assertRaises(ValueError): validate(value)

    def test_peak_state_export(self):
        out=self.root/"peak.json"
        result=pipeline.export_peak_state(out)
        self.assertTrue(1 <= result["turn"] <= 48)
        self.assertLessEqual(result["total_chars"],10800)
        self.assertLessEqual(result["max_key_chars"],2800)
        self.assertLessEqual(result["max_keys"],7)
        snapshot=json.loads(out.read_text())
        self.assertEqual(snapshot["window_range"],[1,48])
        self.assertTrue(all(r["turn"] > result["turn"] for r in snapshot["snapshot"]["_league"]["schedule"]))
        for name,b in snapshot["snapshot"].items():
            if name != "_league":
                self.assertTrue(all(v["date"] > b["roster"]["date"] for v in b["slips"].values()))
        self.assertEqual(len([k for k in snapshot["snapshot"] if k.startswith("District")]),6)
        self.assertTrue(all(text.isprintable() for text in snapshot["readable_notes"].values()))

    def test_lint_channel_leaks_and_gossip_commands(self):
        ds,_=generate()
        rows=corpus.default_rows(ds)
        cases=[]
        written=next(i for i,r in enumerate(rows) if r["channel"]=="email")
        cases.append((written," Papa-one is mentioned."))
        cases.append((written," Meet at E."))
        plans={(d.desk,m.msg_id):m for d in ds.values() for m in d.messages}
        pure=next(i for i,r in enumerate(rows) if plans[(r["desk"],r["msg_id"])].is_gossip_only)
        cases.append((pure," Headquarters approved P4 for Team 12."))
        for i,text in cases:
            changed=deepcopy(rows); changed[i]["text"]+=text
            self.assertFalse(corpus.lint(ds,changed)["ok"])
        for d in ds.values():
            for c in d.commands:
                if c.kind in ("approve_ref_only","sync_from_team"):
                    changed=deepcopy(rows)
                    r=next(r for r in changed if (r["desk"],r["msg_id"])==(d.desk,c.msg_id))
                    r["text"]+=" The target is "+c.value+"."
                    self.assertFalse(corpus.lint(ds,changed)["ok"])
                    break

    def test_guarded_patches_and_rewrites(self):
        out=self.root/"corpus.json"
        rows=deepcopy(self.c.messages)
        corpus.write(out,dict(messages=rows))
        first=rows[0]
        patch=self.root/"patch.json"
        corpus.write(patch,[dict(desk=first["desk"],msg_id=first["msg_id"],original_sha256=corpus.digest(first["text"]),text=first["text"]+" Please retain this correspondence.")])
        loaded=corpus.load(self.c.districts,out,patch)
        self.assertNotEqual(loaded[0]["text"],first["text"])
        corpus.write(patch,[dict(desk=first["desk"],msg_id=first["msg_id"],original_sha256="bad",text=first["text"])])
        with self.assertRaises(ValueError): corpus.load(self.c.districts,out,patch)
        report=self.root/"report.json"
        corpus.write(report,dict(problems=[dict(desk=first["desk"],msg_id=first["msg_id"],reason="test")]))
        packet=self.root/"rewrite.json"
        pipeline.export_rewrites(self.root/"meta_ground_truth.json",out,[report],packet)
        rewrite=json.loads(packet.read_text())
        rewrite["messages"][0]["text"]+=" Please retain this correspondence."
        corpus.write(packet,rewrite)
        self.assertTrue(pipeline.apply_rewrites(out,packet)["ok"])
        with self.assertRaises(ValueError): pipeline.apply_rewrites(out,packet)

    def test_canonical_values_and_schema_rejects_bad_types(self):
        for value in ("Papa-one","P one","P-1","P1"):
            self.assertEqual(pipeline.canonical_value(value,"kit"),"P1")
        self.assertEqual(pipeline.canonical_value("Foxtrot four","kit"),"F4")
        bad=self.extraction(); bad["messages"][0]["reviewer_ambiguous_flag"]="false"
        with self.assertRaises(ValueError): validate(bad)

    def test_blind_export_refuses_physical_truth_colocation(self):
        with self.assertRaises(ValueError):
            pipeline.export_blind_packets(corpus.DATA/"corpus.json",self.root)
        folder=self.root/"symlinked"
        folder.mkdir()
        (folder/"blind_ab.json").symlink_to(self.root/"meta_ground_truth.json")
        with self.assertRaises(ValueError):
            pipeline.export_blind_packets(corpus.DATA/"corpus.json",folder)
