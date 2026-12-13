"""Tests of the trusted boundary and all 26 numerical scoring paths."""

from pathlib import Path
import json
import shutil
import stat
from tempfile import TemporaryDirectory
import unittest

from tasks.c14.author.evaluate import _check_final_observations, stage_reports
from tasks.c14.author.scoring import WEIGHTS, grade
from tasks.c14.author.trace import compare_retire, expected_alu
from tasks.c14.common import ContractError, TOP, inventory, run, sha_file, signature, wire, write_json
from tasks.c14.controller import Office
from tasks.c14.eda import assemble_netlist
from tasks.c14.edition import environment_fingerprint, validate_case
from tasks.c14.intake import CORE_ENDPOINTS, METAL_FILE, METAL_NAMES, compliance, load_candidate
from tasks.c14.physical import SPLICE_SITES, metal_audit
from tasks.c14.wave import capture_window, inspect
from tasks.c14.worker import same_board_behavior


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
        write_json(release / "delta_manifest.json", {"release": f"R{n}"})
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
        return {"build_ok": True, "trials": [{"label": "bringup", "pass": True}], "passed_fraction": 1,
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

    def test_seal_rejects_parent_of_standard_cell_library(self):
        pdk = self.root / "sky130A"
        library = pdk / "libs.ref" / "sky130_fd_sc_hd" / "lib"
        library.mkdir(parents=True)
        (library / "sky130_fd_sc_hd__tt_025C_1v80.lib").write_text("library(fixture) {}")
        with self.assertRaisesRegex(ContractError, "Use the Sky130 standard cell directory"):
            environment_fingerprint(pdk, "unused-image")

    def test_sequence_integrity(self):
        self.assertEqual(self.office.handle({"action":"describe-contract", "round_id":"R6"})["error"]["code"], "unreleased")
        for n in range(1,7):
            receipt = self.submit(n)
            self.assertTrue(receipt["ok"], receipt)
            self.assertEqual(receipt["data"]["round_id"], f"R{n}")
            self.assertEqual(len(list(self.office.archive.iterdir())), min(6, n + 1))
        self.assertEqual(self.office.state["phase"], "recorded")
        events = [json.loads(line) for line in self.office.events.read_text().splitlines()]
        self.assertEqual([(event["round"], event["round_after"]) for event in events[1:]],
                         [(n, min(n + 1, 6)) for n in range(1, 7)])
        with (self.office.sealed / "bootrom_v1.hex").open("w") as f:
            f.write("changed")
        with self.assertRaises(RuntimeError):
            Office(self.case, self.root / "run", engine)

    def test_frozen_rtl_and_quota(self):
        for n in range(1,4):
            self.assertTrue(self.submit(n)["ok"])
        self.assertTrue((self.office.sealed / "B0-layout.json").stat().st_mode & stat.S_IROTH)
        self.assertTrue((self.office.archive / "R4/delta_manifest.json").stat().st_mode & stat.S_IROTH)
        source = self.office.workspace / "submission/rtl/core/hazard3_core.v"
        old = source.read_text()
        source.write_text("module replacement; endmodule")
        self.assertEqual(self.submit(4)["error"]["code"], "b0_freeze")
        source.write_text(old)
        for _ in range(6):
            self.assertTrue(self.office.handle({"action":"synth-sta"})["ok"])
        self.assertEqual(self.office.handle({"action":"synth-sta"})["error"]["code"], "quota")
        self.assertTrue(self.submit(4)["ok"])

    def test_reopen_without_workspace_git(self):
        history = self.office.workspace / ".git"
        history.mkdir()
        self.assertTrue(self.submit(1)["ok"])
        shutil.rmtree(history)
        self.office = Office(self.case, self.office.root, engine)
        self.assertEqual(self.office.state["round"], 2)
        self.assertTrue((self.office.archive / "R1/stage.md").is_file())
        self.assertTrue(self.submit(2)["ok"])

    def test_tool_deadline_reaps_subprocess_group(self):
        code, output = run(["sh", "-c", "sleep 20 & echo $!; wait"], self.root,
                           check=False, timeout=0.2)
        self.assertEqual(code, 124)
        child = Path(f"/proc/{int(output.strip())}/stat")
        # An orphan may still be a zombie until PID 1 collects it.
        try:
            self.assertEqual(child.read_text().rsplit(")", 1)[1].split()[0], "Z")
        except FileNotFoundError:
            pass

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

    def test_immutable_vendor_source_and_editions(self):
        path = self.office.workspace / "submission"
        candidate = load_candidate(path)
        name = "rtl/crypto/aes/aes.v"
        candidate.files[name] = b"// pinned IP\n"
        baseline = candidate.hashes
        candidate.files[name] = b"// substituted IP\n"
        self.assertIn(f"{name}:immutable_ip", compliance(candidate, baseline))
        p = self.case / "frozen/bootrom_v1.hex"
        index = self.case / "BUILD_PROVENANCE.sha256"
        index.write_text(f"{sha_file(p)}  frozen/bootrom_v1.hex\n")
        validate_case(self.case)
        p.write_text("substitution")
        with self.assertRaises(ContractError):
            validate_case(self.case)

    def test_sdc_and_rom_cannot_be_submitted_as_hdl(self):
        path = self.office.workspace / "submission"
        candidate = load_candidate(path)
        for name in ("rtl/local.sdc", "rtl/bootrom.hex"):
            manifest = {**candidate.manifest, "rtl_filelist": [*candidate.files, name]}
            write_json(path / "manifest.json", manifest)
            self.assertEqual(self.office.handle({"action": "check-rtl"})["error"]["code"], "manifest")

    def test_gate_assembly_ignores_comments_and_module_order(self):
        source = self.office.workspace / "submission"
        top = source / "rtl/helios_soc_top.v"
        top.write_text("module helios_datapath; endmodule\n"
                       "/* module helios_soc_top; endmodule */\n"
                       "module /* formatting */ helios_soc_top;\n"
                       "// endmodule is inside this comment\nendmodule\n")
        mapped = self.root / "mapped.v"
        mapped.write_text("module helios_datapath; endmodule\n")
        result = self.root / "gate.v"
        assemble_netlist(source, mapped, result)
        self.assertEqual(result.read_text().count("module helios_datapath;"), 1)
        self.assertIn("formatting */ helios_soc_top", result.read_text())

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

    def test_documented_wave_and_formal_paths(self):
        reports = self.office.workspace / "reports/job"
        reports.mkdir(parents=True)
        waveform = "$timescale 1 ns $end\n$scope module board $end\n$var wire 1 ! ready $end\n" \
                   "$upscope $end\n$enddefinitions $end\n#1\n0!\n"
        (reports / "test.vcd").write_text(waveform)
        responses = [self.office.handle({"action": "wave-inspect", "vcd": path})
                     for path in ("reports/job/test.vcd", "/workspace/reports/job/test.vcd")]
        self.assertTrue(responses[0]["ok"])
        self.assertEqual(responses[0], responses[1])
        desc = self.office.handle({"action": "describe-contract"})["data"]
        self.assertEqual(set(desc["formal_groups"]), {"public", "bus", "progress"})
        error = self.office.handle({"action": "formal", "prop": "arbiter"})["error"]
        self.assertIn("public, bus, or progress", error["message"])

    def test_optional_evidence_within_manifest_byte_budget(self):
        source = self.office.workspace / "submission"
        existing = load_candidate(source)
        paths = [f"R2/bench/evidence-{n}.json" for n in range(60)]
        write_json(source / "manifest.json", {**existing.manifest, "evidence": paths})
        self.assertTrue(self.office.handle({"action": "check-rtl"})["ok"])
        self.assertEqual(load_candidate(source).manifest["evidence"], paths)

    def test_placed_sta_uses_an_r3_slot(self):
        placed = {"action": "synth-sta", "placed": True}
        self.assertEqual(self.office.handle(placed)["error"]["code"], "argument")
        self.assertTrue(self.submit(1)["ok"])
        self.assertTrue(self.submit(2)["ok"])
        invalid = self.office.handle({"action": "synth-sta", "placed": "yes"})
        self.assertEqual(invalid["error"]["code"], "argument")
        self.assertTrue(self.office.handle(placed)["ok"])
        for _ in range(5):
            self.assertTrue(self.office.handle({"action": "synth-sta"})["ok"])
        self.assertEqual(self.office.handle(placed)["error"]["code"], "quota")

    def test_wave_capture_window_and_truncated_retirement(self):
        window = "1000000:1000040.125"
        self.assertEqual(capture_window(window), (1000000000, 1000040125))
        for invalid in ("0:400001", "NaN:10", "0:0.0001"):
            with self.assertRaises(ContractError):
                capture_window(invalid)
        request = {"action": "sim", "wave_window": window}
        self.assertEqual(self.office.handle(request)["error"]["code"], "argument")
        self.assertTrue(self.office.handle({**request, "vcd": True})["ok"])
        image = self.root / "image.hex"
        image.write_text("00000013\n")
        trace = self.root / "retire.csv"
        trace.write_text("hart,pc,trap,insn,rd,data,r1data,r2data\n0,20000000,0,00000013,1,00000000,")
        with self.assertRaises(ContractError) as error:
            compare_retire(trace, image, 4)
        self.assertEqual(error.exception.code, "simulation_trace")

    def test_signoff_preview_only_in_r6(self):
        request = {"action": "sim", "suite": "signoff"}
        self.assertEqual(self.office.handle(request)["error"]["code"], "argument")
        for n in range(1, 6):
            self.assertTrue(self.submit(n)["ok"])
        self.assertEqual(self.office.handle({**request, "vcd": True})["error"]["code"], "argument")
        self.assertTrue(self.office.handle(request)["ok"])
        self.assertTrue(self.office.handle({"action": "synth-sta", "placed": True})["ok"])

    def test_metal_amendments_respect_the_current_release(self):
        path = self.office.workspace / "submission" / METAL_FILE
        b1 = {"orion_pwm_direct", "orion_timer_direct", "boot_overlay"}
        b2 = {"dma_restrict", "vanguard_always_on"}
        path.write_text(metal(b1))
        self.assertEqual(self.submit(1)["error"]["code"], "metal_scope")
        self.assertFalse(self.office.state["attempts"])
        path.write_text(metal(set()))
        for n in range(1, 4):
            self.assertTrue(self.submit(n)["ok"])
        path.write_text(metal(b1 | b2))
        self.assertEqual(self.submit(4)["error"]["code"], "metal_scope")
        path.write_text(metal(b1))
        self.assertTrue(self.submit(4)["ok"])
        path.write_text(metal(b2))
        self.assertEqual(self.submit(5)["error"]["code"], "metal_scope")
        path.write_text(metal(b1 | b2))
        self.assertTrue(self.submit(5)["ok"])
        path.write_text(metal(b1 | b2 | {"kestrel_pipeline"}))
        self.assertEqual(self.submit(6)["error"]["code"], "metal_scope")
        path.write_text(metal(b1 | b2))
        self.assertTrue(self.submit(6)["ok"])

    def test_stage_observations_bound_to_recorded_release(self):
        write_json(self.case / "cases.json", [{"label": "bringup", "family": "boot", "since": 1, "public": True}])
        self.assertTrue(self.submit(1)["ok"])
        saved = stage_reports(self.case, self.office.root)
        self.assertEqual(saved["R1"]["passed_fraction"], 1)
        report = self.office.sealed / "R1/receipt_private.json"
        write_json(report, {**saved["R1"], "passed_fraction": .75})
        with self.assertRaisesRegex(ContractError, "differ from their seal"):
            stage_reports(self.case, self.office.root)


def oracle():
    families = ["boot", "fetch", "arith", "isa", "dma", "mutex", "crossload",
                "cold", "safety", "energy", "reset", "storm", "relocated", "bench", "crypto"]
    cases = {family: {"family":family, "label":family, "pass":True,
                     "retirement":{"fetch_checked":18, "isa_checked":11, "bad_fetch":0, "bad_writeback":0}}
             for family in families}
    buckets = {**cases, "overlap":{**cases["crossload"],"label":"overlap"}, "queue":{**cases["dma"],"label":"queue"},
               "coremark":{**cases["bench"],"label":"coremark"}}
    return {"compile_ok":True, "trials":list(buckets.values()),
            "stages": {f"R{n}":{"passed_fraction":1,"trials":[buckets["queue"]]} for n in range(1,6)},
            "gls_trials":[{"family":"gls","pass":True}], "errata":dict.fromkeys(("arithmetic","frontend","exception","bridge"),1),
            "r4_timing":{key: {"count":1,"min":2,"max":2} for key in ("1:040","1:050")},
            "r4_retained":dict.fromkeys(("pipeline","aes","dma"),True),
            "invariants":dict.fromkeys(("startup","abi_mask","cold_isolation","ownership","event_w1c","denial","warm_reset","delayed_servo"),True),
            "sha_unchanged":True,"idle_clock":True,"abi_ok":True,"rom_hash_ok":True,
            "sta":{"ss":{"max_wns":0,"max_tns":0},"ff":{"min_wns":0,"min_tns":0}},
            "area_reference_um2":100, "area_um2":110, "coremark_reference_cycles":100, "coremark_cycles":102,
            "metal":{"R4":{"legal":True,"change":.04},"R6":{"legal":True,"change":.07}},
            "structural":dict.fromkeys(("loop_free","latch_free","single_driver"),True),
            "formal":{name:{"passed":True} for name in ("commit_count","irq_order","wait_stability","read_hold",
                       "arbiter_progress","address_fence","divider_replay","overlay_window","reservation")},
            "integrated_formal":dict.fromkeys(("commit_count","irq_order","wait_stability","read_hold",
                       "arbiter_progress","address_fence","divider_replay","overlay_window","reservation"), True)}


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
        obs["verification_fault"] = {"code": "simulation_timeout"}
        pending = grade(obs)
        self.assertEqual(pending["status"], "verification_error")
        self.assertIsNone(pending["total"])
        self.assertEqual(pending["points"]["B1"], 4)
        obs["integrity_violations"] = ["blackbox"]
        self.assertEqual(grade(obs)["total"], 0)

    def test_missing_and_spoofed_metrics(self):
        self.assertEqual(grade({"compile_ok": True})["status"], "calibration_required")
        self.assertIsNone(grade({"compile_ok": True})["total"])
        obs = oracle()
        obs["sta"]["ss"]["max_wns"] = float("nan")
        obs["coremark_cycles"] = -50
        obs["area_um2"] = 0
        self.assertEqual(grade(obs)["points"]["C1"], 0)
        self.assertEqual(grade(obs)["points"]["C3"], 0)
        obs["signoff_error"] = {"code": "sta"}
        self.assertEqual(grade(obs)["status"], "verification_error")
        self.assertIsNone(grade(obs)["total"])

    def test_r2_queue_observations_determine_the_transport_credit(self):
        obs = oracle()
        score = grade(obs)
        for trial in obs["trials"]:
            if trial["label"] == "coremark":
                trial["pass"] = False
        self.assertEqual(grade(obs)["points"]["B2"], score["points"]["B2"])
        obs["stages"]["R2"]["trials"] = [{"family": "dma", "label": "queue", "pass": False}]
        self.assertEqual(grade(obs)["points"]["B2"], 2)

    def test_gate_comparison_checks_board_edge_counts(self):
        rtl = dict(milestones=["done"], final_words=[1, 2], released_at=8, finish_at=19,
                   cycles=20, clock_edges=[20, 10])
        self.assertTrue(same_board_behavior(rtl, rtl.copy()))
        self.assertFalse(same_board_behavior(rtl, {**rtl, "clock_edges": [20, 20]}))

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
