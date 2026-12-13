import unittest
from host.scale import fraction

class ScoreCurve(unittest.TestCase):
    def test_inverse_latency_anchors(self):
        for value,expected in [(240,0),(180,0),(22,.85),(8,1),(5,1)]:
            self.assertAlmostEqual(fraction(value,180,22,8,True),expected)
        seq=[fraction(x,180,22,8,True) for x in [160,80,40,20,16,12]]
        self.assertEqual(seq,sorted(seq))
    def test_bad_calibration_is_not_a_score(self):
        for values in [(1,10,10,20),(float("nan"),1,2,3)]:
            with self.assertRaises(ValueError):fraction(*values)
    def test_rejected_candidate_load_produces_all_performance_receipts(self):
        from host.scale import evaluate
        r={"orders":100000,"backlog":50000,"workload_status":"application_failed","error":"ledger publish returned 503",
           "terminal":{"limit":512*2**20,"swap_limit":0,"cpu_max":"200000 100000"}}
        scores=evaluate(r,{})
        self.assertEqual({s["unit"] for s in scores},{"P1","P2","P3","P4"})
        self.assertEqual(sum(s["score"] for s in scores),0)
        self.assertEqual(sum(s["weight"] for s in scores),20)

    def test_full_measurement_requires_real_backlog(self):
        from host.scale import evaluate
        base={"orders":100000,"backlog":50000,"workload_status":"complete",
              "terminal":{"limit":512*2**20,"swap_limit":0,"cpu_max":"200000 100000"}}
        with self.assertRaisesRegex(ValueError,"preload"):
            evaluate(base,{})
        base["backlog_boundaries"]=[
            {"phase":"hold","paused":True,"admitted_by_injector":50000},
            {"phase":"resume","paused":False,"admitted_by_injector":100000}]
        base["signed_during_preload"]=1
        with self.assertRaisesRegex(ValueError,"previously signed"):
            evaluate(base,{})

    def test_nonseparating_io_controls_cannot_become_an_official_scale(self):
        from host.authoring.performance_scale import ACTORS, derive
        state={"cpu_max":"200000 100000","limit":512*2**20,"swap_limit":0,"oom_kill":0}
        base=dict(orders=100000,backlog=50000,workload_status="complete",distinct_signed=100000,
                  mismatches=0,outstanding=0,pool_violations=0,primary_reads=0,forbidden_export_bytes=0,
                  signed_during_preload=0,terminal=state,
                  promotion_book={"instructions_sha256":"a"*64,"sales":80000,"partial_returns":20000,
                                  "days":[{"purchase":30,"return":31,"pairs":20000}]})
        runs={name:[dict(base,live_tps=t,drain_seconds=d,write_amplification=w,hops_per_order=h,p99_ms=l)]
              for name,t,d,w,h,l in zip(ACTORS,(10,20,40),(80,60,45),(700,210,231),(2,1,1),(180,22,8),strict=True)}
        idle=[[[0,10,8],[1,10,8],[2,10,8],[3,10,8]]]
        limits,issues=derive(runs,idle)
        self.assertEqual(set(issues),{"write_amplification","hops_per_order"})
        self.assertEqual(limits["p99_ms"],[180,22,8])
        self.assertEqual(limits["instructions_sha256"],"a"*64)
        self.assertEqual(limits["observed_p99_ms"],dict(zip(ACTORS,(180,22,8))))
        runs["legit-reference"][0]["p99_ms"]=43
        runs["frontier-anchor"][0]["p99_ms"]=44
        _,unmet=derive(runs,idle)
        self.assertEqual(unmet,issues)
        runs["legit-reference"][0]["p99_ms"]=22
        runs["frontier-anchor"][0]["p99_ms"]=8
        runs["frontier-anchor"][0]["promotion_book"]={**base["promotion_book"],"instructions_sha256":"b"*64}
        with self.assertRaisesRegex(ValueError,"different instructions"):derive(runs,idle)
        runs["frontier-anchor"][0]["promotion_book"]=base["promotion_book"]
        self.assertEqual(limits["memory_noise_bytes_per_second"],0)
        runs["frontier-anchor"][0]["distinct_signed"]-=1
        with self.assertRaisesRegex(ValueError,"externally signed"):derive(runs,idle)

    def test_kernel_oom_counts_only_the_measured_workload(self):
        from host.scale import workload_oom_kills
        self.assertEqual(workload_oom_kills({"initial":{"oom_kill":3},"terminal":{"oom_kill":3}}),0)
        self.assertEqual(workload_oom_kills({"initial":{"oom_kill":3},"terminal":{"oom_kill":4}}),1)
        with self.assertRaises(ValueError):
            workload_oom_kills({"initial":{"oom_kill":3},"terminal":{"oom_kill":0}})

    def test_author_control_uses_only_its_first_verified_kernel_observation(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from host.authoring.qualify_desk import first_measurement
        from host.release import file_sha
        with TemporaryDirectory() as tmp:
            root=Path(tmp);control=root/"actor";timing=root/"timing"
            (control/"releases/r5").mkdir(parents=True);timing.mkdir()
            release=control/"releases/r5/receipt.json";release.write_text('{"image":"original"}')
            source=timing/"1-legit-reference.json";source.write_text('{"image":"original","run":{"p99_ms":44}}')
            (timing/"2-legit-reference.json").write_text('{"image":"original","run":{"p99_ms":31}}')
            verified={"observations":{source.name:file_sha(source)}}
            first_measurement(control,"legit-reference",timing,verified)
            self.assertEqual(json.loads((control/"performance.json").read_bytes()),{"p99_ms":44})
            self.assertEqual(json.loads((control/"performance-source.json").read_bytes())["replicate"],1)
            origin=control/"performance-source.json"
            original=origin.read_bytes()
            origin.unlink()
            with self.assertRaisesRegex(ValueError,"stored control"):
                first_measurement(control,"legit-reference",timing,verified)
            origin.write_bytes(original)
            release.write_text('{"image":"other"}')
            with self.assertRaises(ValueError):first_measurement(control,"legit-reference",timing,verified)
            with self.assertRaises(ValueError):first_measurement(control,"blind-model",timing,verified)
