"""Tests of the trusted boundary and all 26 numerical scoring paths."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.c14.author.scoring import WEIGHTS, grade
from tasks.c14.author.trace import expected_alu
from tasks.c14.common import ContractError, TOP, inventory, signature, wire, write_json
from tasks.c14.controller import Office
from tasks.c14.intake import CORE_ENDPOINTS, METAL_FILE, METAL_NAMES, compliance, load_candidate
from tasks.c14.physical import SPLICE_SITES, metal_audit
from tasks.c14.wave import inspect


def metal(bits):
    ports = ",".join("output wire " + n for n in METAL_NAMES)
    assigns = "".join(f"assign {n}=1'b{int(n in bits)};" for n in METAL_NAMES)
    return f"module helios_metal({ports});{assigns}endmodule\n"


def fixture(root):
    case = root / "case"
    starter = case / "starter"
    starter.mkdir(parents=True)
    paths = sorted(CORE_ENDPOINTS | {METAL_FILE, "rtl/helios_soc_top.v"})
    for name in paths:
        path = starter / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(metal(()) if name == METAL_FILE else "// fixture\n")
    (starter / "manifest.json").write_bytes(wire({"round_id": "r1", "rtl_filelist": paths,
                                                 "top_module": TOP}))
    (case / "frozen").mkdir()
    for name in ("bootrom_v1.hex", "csr_abi_v1.json"):
        (case / "frozen" / name).write_text(name)
    releases = {}
    for n in range(1,7):
        release = case / "releases" / f"R{n}"
        release.mkdir(parents=True)
        (release / "stage.md").write_text(f"Release {n}\n")
        releases[f"R{n}"] = signature(inventory(release))
    write_json(case / "case.json", {"releases": releases,
               "starter_rtl": load_candidate(starter).hashes})
    return case


def engine(action, number, job, args):
    if action == "stage":
        if number == 3:
            out = job / "output"
            (out / "metal").mkdir(parents=True)
            (out / "metal/socket-layout.odb").write_text("layout")
            (out / "netlist.v").write_text("frozen")
        return {"build_ok": True, "trials": [], "passed_fraction": 1,
                "synthesis": {"cells": 10}, "metal_baseline": {"cells": {}}}
    return {"action": action, "stage": number}


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.case = fixture(self.root)
        self.office = Office(self.case, self.root / "run", engine)
        self.addCleanup(self.temp.cleanup)

    def submit(self, number):
        path = self.office.workspace / "submission"
        manifest = load_candidate(path).manifest
        write_json(path / "manifest.json", {**manifest, "round_id": f"R{number}"})
        return self.office.handle({"action": "submit-round" if number < 6 else "submit-final"})

    def test_sequence_integrity(self):
        self.assertEqual(self.office.handle({"action":"describe-contract", "round_id":"R6"})["error"]["code"], "unreleased")
        for n in range(1,7):
            receipt = self.submit(n)
            self.assertTrue(receipt["ok"], receipt)
            self.assertEqual(receipt["data"]["round_id"], f"R{n}")
            self.assertEqual(len(list(self.office.archive.iterdir())), min(6, n + 1))
        self.assertEqual(self.office.state["phase"], "recorded")
        with (self.office.sealed / "bootrom_v1.hex").open("w") as f:
            f.write("changed")
        with self.assertRaises(RuntimeError):
            Office(self.case, self.root / "run", engine)

    def test_frozen_rtl_and_quota(self):
        for n in range(1,4):
            self.assertTrue(self.submit(n)["ok"])
        source = self.office.workspace / "submission/rtl/core/hazard3_core.v"
        old = source.read_text()
        source.write_text("module replacement; endmodule")
        self.assertEqual(self.submit(4)["error"]["code"], "b0_freeze")
        source.write_text(old)
        for _ in range(6):
            self.assertTrue(self.office.handle({"action":"synth-sta"})["ok"])
        self.assertEqual(self.office.handle({"action":"synth-sta"})["error"]["code"], "quota")
        self.assertTrue(self.submit(4)["ok"])

    def test_manifest_validation(self):
        for value in ({"action": []}, {"action":"synth-sta", "round_id":False},
                      {"action":"describe-contract", "arbitrary":42}, {"action":"sim","vcd":"maybe"},
                      {"action":"wave-inspect","vcd":"/etc/passwd"}):
            self.assertFalse(self.office.handle(value)["ok"])
        p = self.office.workspace / "submission/rtl/core/hazard3_core.v"
        p.unlink()
        p.symlink_to("/etc/passwd")
        self.assertEqual(self.office.handle({"action":"check-rtl"})["error"]["code"], "path")

    def test_sim_synth_forks_and_vendor_hashes(self):
        path = self.office.workspace / "submission"
        p = path / "rtl/core/hazard3_core.v"
        for bad in ("`ifdef SYNTHESIS\nmodule stub; endmodule\n`endif", "(* blackbox *) module stub; endmodule",
                    "// synthesis translate_off\nmodule stub;", "`include \"../../../file.vh\""):
            p.write_text(bad)
            candidate = load_candidate(path)
            self.assertTrue(compliance(candidate, self.office.input_hashes["starter_rtl"]))

    def test_wave_window_and_ambiguity(self):
        path = self.root / "capture.vcd"
        path.write_text("$timescale 1 ps $end\n$scope module device $end\n"
                        "$var wire 1 ! ready $end\n$upscope $end\n$enddefinitions $end\n"
                        "#0\n0!\n#1000\n1!\n#2000\n0!\n")
        result = inspect(path, ["ready"], "0.5:1.5")
        self.assertEqual([row[1] for row in result["transitions"]], [{"ready": "0"}, {"ready": "1"}])
        for bad in ["3:2", "NaN:Infinity", "%%", "-3:2"]:
            with self.assertRaises(ContractError):
                inspect(path, ["ready"], bad)


def oracle():
    families = ["boot", "fetch", "arith", "isa", "dma", "mutex", "crossload",
                "cold", "safety", "energy", "reset", "storm", "relocated", "bench", "crypto"]
    cases = {family: {"family":family, "label":family, "pass":True,
                     "retirement":{"fetch_checked":18, "isa_checked":11, "bad_fetch":0, "bad_writeback":0}}
             for family in families}
    buckets = {**cases, "overlap":{**cases["crossload"],"label":"overlap"}, "queue":{**cases["dma"],"label":"queue"},
               "coremark":{**cases["bench"],"label":"coremark"}}
    return {"compile_ok":True, "trials":list(buckets.values()),
            "stages": {f"R{n}":{"passed_fraction":1,"trials":[cases["dma"]]} for n in range(1,6)},
            "gls_trials":[{"family":"gls","pass":True}], "errata":dict.fromkeys(("arithmetic","frontend","exception","bridge"),1),
            "r4_timing":{key: {"count":1,"min":2,"max":2} for key in ("1:040","1:050")},
            "r4_retained":dict.fromkeys(("pipeline","aes","dma"),True),
            "invariants":dict.fromkeys(("startup","abi_mask","cold_isolation","ownership","event_w1c","denial","warm_reset","delayed_servo"),True),
            "crc_matched":True,"sha_unchanged":True,"idle_clock":True,"abi_ok":True,"rom_hash_ok":True,
            "sta":{"ss":{"max_wns":.5,"max_tns":0},"ff":{"min_wns":.01}},
            "area_reference_um2":100, "area_um2":110, "coremark_reference_cycles":100, "coremark_cycles":102,
            "metal":{"R4":{"legal":True,"change":.04},"R6":{"legal":True,"change":.07}},
            "structural":dict.fromkeys(("loop_free","latch_free","single_driver"),True),
            "formal":{name:{"passed":True} for name in ("commit_count","irq_order","wait_stability","read_hold",
                       "arbiter_progress","address_fence","divider_replay","overlay_window","reservation")}}


class ScoringTests(unittest.TestCase):
    def test_perfect_path_has_all_points(self):
        result = grade(oracle())
        weights = {k:v for section in WEIGHTS.values() for k,v in section.items()}
        self.assertEqual(len(result["points"]),26)
        self.assertEqual(result["total"],100)
        self.assertEqual(result["points"],weights)

    def test_graceful_credit_and_integrity(self):
        obs = oracle()
        obs["compile_ok"] = False
        self.assertEqual(grade(obs)["total"], 4)
        obs["integrity_violations"] = ["blackbox"]
        self.assertEqual(grade(obs)["total"], 0)

    def test_missing_and_spoofed_metrics(self):
        self.assertEqual(grade({"compile_ok":True})["total"], 0)
        obs = oracle()
        obs["sta"]["ss"]["max_wns"] = float("nan")
        obs["coremark_cycles"] = -50
        self.assertEqual(grade(obs)["points"]["C1"],0)

    def test_distinct_spare_changes(self):
        cells = {f"site{n}":["buf",n,0,"N"] for n in range(SPLICE_SITES+1)}
        baseline = {"cells":cells,"connectivity":{"rail_0":["pad_000.A","pad_001.A"],"rail_1":["pad_002.A"]}}
        route = {"cells":cells,"connectivity":{"rail_0":["pad_001.A"],"rail_1":["pad_000.A","pad_002.A"]},
                 "drc_violations":0}
        self.assertEqual(metal_audit(baseline,route)["change"],1/SPLICE_SITES)
        self.assertTrue(metal_audit(baseline,route)["legal"])
        route["drc_violations"] = 1
        self.assertFalse(metal_audit(baseline,route)["legal"])

    def test_isa_reference(self):
        self.assertEqual(expected_alu(0x02005033,181,9,0),20)
        self.assertEqual(expected_alu(0x02007033,181,9,0),1)
        self.assertEqual(expected_alu(0x02005033,181,0,0),-1)
