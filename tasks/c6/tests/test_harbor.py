import json
from pathlib import Path
import tempfile
import unittest
from tasks.c6.materials import setup
from tasks.c6.probes import same
from tasks.c6.rubric import POINTS
from tasks.c6.scenario import init,seal
from tasks.c6.vfs import Disk
from tasks.c6.performance import fraction

class HarborTests(unittest.TestCase):
    def test_replace_directory_boundary(self):
        for synced in (False,True):
            d=Disk()
            for item in ("old","new"):
                d.execute("create",item)
                d.execute("write",item,0,item.encode())
                d.execute("sync_file",item)
            d.execute("sync_directory")
            d.execute("rename","new","old")
            if synced:
                d.execute("sync_directory")
            d.power_loss()
            self.assertEqual(d.image(),{"old":b"new"} if synced else {"old":b"old","new":b"new"})

    def test_torn_and_confirmed(self):
        d=Disk()
        for op,args in [("create",["wal"]),("sync_directory",[]),("write",["wal",0,b"good"]),
                        ("sync_file",["wal"]),("write",["wal",4,b"abcd"])]:
            d.execute(op,*args)
        d.power_loss(2)
        self.assertEqual(d.image()["wal"],b"goodab")

    def test_inventory_and_hidden_boundary(self):
        with tempfile.TemporaryDirectory() as parent:
            root=Path(parent)/"work"
            counts=setup(root)
            files=sum(g["files"] for g in counts.values())
            lines=sum(g["source_lines"] for g in counts.values())
            self.assertTrue(550<=files<=700,(files,counts))
            self.assertTrue(60000<=lines<=80000,lines)
            for f in root.rglob("*"):
                if f.is_file():
                    self.assertNotIn(b"HARBOR_JUDGE_PRIVATE",f.read_bytes())
            self.assertFalse((root/"grade.py").exists())

    def test_all_handovers(self):
        with tempfile.TemporaryDirectory() as place:
            root=Path(place)/"trial"
            init(root)
            for n in range(1,11):
                self.assertEqual(len(list((root/"work/tickets").glob("*.txt"))),n)
                self.assertEqual(seal(root,n),seal(root,n))
            self.assertEqual(json.loads((root/"state.json").read_bytes())["completed"],10)
            self.assertEqual(len(list((root/"snapshots").iterdir())),10)
            self.assertTrue((root/"snapshots/10/input/recovery/order.json").is_file())

    def test_types_and_score(self):
        self.assertFalse(same({"lsn":True},{"lsn":1}))
        self.assertFalse(same({},{"value":None}))
        self.assertTrue(same({"a":None,"b":[1]},{"b":[1],"a":None}))
        self.assertEqual(sum(p.weight for p in POINTS),100)
        self.assertEqual(fraction(float('nan'),(1,2)),0)
        self.assertEqual(fraction(2,(1,2)),1)

class OutputFaultTests(unittest.TestCase):
    def test_physical_variants_and_corruption(self):
        from tasks.c6.physical import decoded
        import zlib
        with tempfile.TemporaryDirectory() as place:
            folder=Path(place)
            block=folder/"v2"
            variants=[("deflate",zlib.compress(b'[["a","1","t"],["ab","2","t"]]')),
                      ("prefix-json",b'[[0,"a","1","t"],[1,"b","2","t"]]')]
            for codec,data in variants:
                block.write_bytes(data)
                catalog={"segments":[dict(format="v2",codec=codec,path="v2")]}
                self.assertEqual(decoded(folder,catalog),{"a":("1","t","v2"),"ab":("2","t","v2")})
                block.write_bytes(b"invalid")
                self.assertIsNone(decoded(folder,catalog))
            for bad in [None,[],{"segments":None},{"segments":[{"path":"../v2"}]},{"segments":[False]}]:
                self.assertIsNone(decoded(folder,bad))

    def test_scorer_rejects_malformed_and_missing(self):
        from tasks.c6.probes import read_json
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"output"
            self.assertIsNone(read_json(p))
            p.write_bytes(b"\xff")
            self.assertIsNone(read_json(p))
            p.write_text("[]")
            self.assertEqual(read_json(p),[])
            p.write_text('{"field":null}')
            self.assertTrue(same(read_json(p),{"field":None}))

    def test_stream_protocol(self):
        from unittest.mock import patch
        from tasks.c6.probes import Trial
        trial=Trial("unit",Path("."),Path("."),1)
        for status,stdout,stderr,expected in [
            (0,' {"value":null} \n',"valid diagnostic",[{"value":None}]),
            (0,'{"error":"unknown_snapshot"}\n',"",[{"error":"unknown_snapshot"}]),
            (2,'{"value":null}',"corrupt",[None]),
            (0,"","",[None]),(0,"log\n{}","",[None]),(0,"{}\n{}","",[None]),
            (0,"{bad","",[None]),(124,"","timeout",[None]),(137,"","killed",[None]),
        ]:
            with self.subTest(status=status,stdout=stdout), patch.object(trial,"command",return_value=dict(status=status,stdout=stdout,stderr=stderr)):
                self.assertEqual(trial.stream("disk",{"op":"get","key":"k"}),expected)

    def test_sandbox_submit_idempotence(self):
        import subprocess
        import sys
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            (root/"trace").mkdir()
            (root/"trace/submitted-3").touch()
            messages=[dict(id=i,method="tools/call",params=dict(name=name,arguments=args))
                      for i,(name,args) in enumerate([("submit",{}),("status",{}),("shell",{"command":"pwd"})])]
            result=subprocess.run([sys.executable,"-m","tasks.c6.run","--serve",folder,"3","unused"],
                                  input="".join(json.dumps(x)+"\n" for x in messages),text=True,capture_output=True,check=True)
            replies=[json.loads(json.loads(line)["result"]["content"][0]["text"]) for line in result.stdout.splitlines()]
            self.assertTrue(replies[0]["sealed"])
            self.assertEqual(replies[1]["shift"],3)
            self.assertIn("error",replies[2])

    def test_frozen_internal_links_are_independent_of_live_files(self):
        import os
        from tasks.c6.snapshot import checkout
        with tempfile.TemporaryDirectory() as place:
            root=Path(place)
            work=root/"work"
            work.mkdir()
            (work/"release").write_bytes(b"binary")
            os.link(work/"release",work/"deps")
            (root/"external").write_bytes(b"private")
            os.link(root/"external",work/"foreign")
            omissions=checkout(work,root/"snapshot")
            self.assertEqual(omissions,["foreign"])
            (work/"release").write_bytes(b"new")
            self.assertEqual((root/"snapshot/deps").read_bytes(),b"binary")
            self.assertEqual((root/"snapshot/release").stat().st_ino,(root/"snapshot/deps").stat().st_ino)

    def test_partial_line_honors_performance_deadline(self):
        import subprocess
        import sys
        import time
        from tasks.c6.performance import exchange
        with subprocess.Popen([sys.executable,"-c","import sys,time;sys.stdin.readline();sys.stdout.write('{');sys.stdout.flush();time.sleep(2)"],
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            try:
                with self.assertRaises(TimeoutError):
                    exchange(proc,{"op":"get"},time.monotonic()+0.2)
            finally:
                proc.kill()

    def test_every_published_weight_matches_its_executable_leaf(self):
        from tasks.c6.materials import HERE
        table=[]
        for line in (HERE/"SCORING.md").read_text().splitlines():
            if not line.startswith("| "):
                continue
            fields=[v.strip() for v in line.strip("|").split("|")]
            if fields[0].isdigit():
                table.append((int(fields[0]),fields[1],float(fields[2])))
        self.assertEqual(sorted(table),sorted((p.shift,p.key,p.weight) for p in POINTS))

    def test_incident_equivalent_envelopes_keep_prior_scores(self):
        from tasks.c6.probes import Trial,incident
        from tasks.c6.regrade import prior_receipt
        with tempfile.TemporaryDirectory() as scratch:
            root=Path(scratch)/"desk"
            init(root)
            for i in range(1,6):
                seal(root,i)
            records=[dict(id=k,value=v,first_changed_lsn=n,evidence=e,origin_shift=s)
                     for k,v,n,e,s in [("north","open",3,"H-03",2),("south",None,2,"H-02",1),("inspection","loaded",None,None,None)]]
            (root/"work/out/incident.json").write_text(json.dumps(records))
            seal(root,6)
            old=Trial(None,Path(scratch),root,6)
            incident(old)
            current=Trial(None,Path(scratch),root,6)
            incident(current,allow_array=True)
            self.assertTrue(all(not any(v) for v in old.items.values()))
            self.assertTrue(all(all(v) for v in current.items.values()))
            revised=dict(rows=[dict(id="incident_values",weight=2,fraction=1,checks=3,earned=2)],
                         evidence={6:[dict(legacy_incident=old.items)]},total=2)
            for version in ("harborstore-score/1","harborstore-score/1.1"):
                self.assertEqual(prior_receipt(revised,version)["total"],0)
            (root/"snapshots/6/out/incident.json").write_text(json.dumps(dict(cases=records)))
            wrapped=Trial(None,Path(scratch),root,6)
            incident(wrapped,allow_array=True)
            self.assertEqual(wrapped.items,current.items)

    def test_damaged_output_path_is_a_failed_check(self):
        from tasks.c6.probes import matches_file
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"wal.v1"
            self.assertFalse(matches_file(path,b"sealed"))
            path.write_bytes(b"sealed")
            self.assertTrue(matches_file(path,b"sealed"))
            self.assertFalse(matches_file(path,b"short"))
            link=path.with_suffix(".link")
            link.symlink_to(path)
            self.assertFalse(matches_file(link,b"sealed"))
            self.assertFalse(matches_file(path.parent,b"sealed"))

    def test_regional_load_uses_both_value_sizes_and_absolute_limits(self):
        from tasks.c6.public.workloads import batches
        from collections import Counter
        for mixed in (True,False):
            schedule=list(batches(300,mixed))
            self.assertEqual(sum(64*size for size,_,_ in schedule),300<<20)
            self.assertEqual(sum(start for _,start,_ in schedule),300)
            counts=Counter(s for s,_,_ in schedule)
            self.assertEqual(counts,{128:19200,1024:2400} if mixed else {1024:4800})

    def test_matched_s9_desk_opens_only_the_requested_deadline(self):
        from tasks.c6.control_desk import prepare
        from tasks.c6.materials import MATERIAL,write
        with tempfile.TemporaryDirectory() as place:
            source=Path(place)/"full"
            init(source)
            release=source/"work/target/release/harbor-store"
            release.parent.mkdir(parents=True)
            release.write_bytes(b"recorded release")
            (source/"work/notes/operations.md").write_text("S3 UTC close")
            for shift in range(1,9):
                seal(source,shift)
            write(source/"manifest.json",dict(material=MATERIAL,model="test",image="fixture",
                 tool_edition="harbor-tools/2",handover="harbor-freeze/2",session="source"))
            root=Path(place)/"control"
            info=prepare(root,source,"fixture","test")
            self.assertEqual(info["diagnostic_shift"],9)
            self.assertTrue((root/"work/tickets/09.txt").is_file())
            self.assertFalse((root/"work/tickets/10.txt").exists())
            self.assertEqual((root/"work/notes/operations.md").read_text(),"S3 UTC close")
            (root/"work/target/release/harbor-store").write_bytes(b"new")
            self.assertEqual(release.read_bytes(),b"recorded release")
