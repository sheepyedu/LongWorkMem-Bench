"""Host-side stage controller and virtual rig for one isolated participant."""

from concurrent.futures import ThreadPoolExecutor
import csv
import gzip
from hashlib import sha256
import io
from pathlib import Path
import shutil
import tarfile
from socketserver import StreamRequestHandler, ThreadingMixIn, UnixStreamServer
from threading import RLock
from time import time
from uuid import uuid4

import numpy as np

from tasks.c15 import MATERIAL, ROUNDS
from tasks.protocol import C15_INTERFACE
from .metrics import decode, mean_abs, rms
from .publication import PUBLIC, REVISIONS, publish
from .records import CHANNELS, CORES, CORE_CELLS, CURRENT_IDS, Record, SENSOR_CELLS, THERMALS, load_bank, observation
from .runtime import case_process, material_candidate, parse_json, read_json, save, snapshot, wire
from .scenes import STARTER, opaque, pack_case

LIMIT = 6
MAX_ATTEMPTS = 3
QUESTIONS = {
    "R1": ("docs/r1.md",),
    "R2": ("docs/r2.md", "evidence/hypotheses.json"),
    "R3": ("docs/r3.md",),
    "R4": ("docs/r4.md", "evidence/historical_corrections.csv"),
    "R5": ("docs/r5.md", "evidence/hypotheses.json"),
    "R6": ("docs/r6.md",),
}
PLAN_FIELDS = {"program", "ambient_C", "inlet_C", "flow_L_min", "current_A", "profile", "duration_s", "soc0", "age", "fault"}
PROFILES = ("pulse", "charge", "hill", "restart", "US06", "LA92", "UDDS", "WLTP")
HYPOTHESIS_IDS = {2: "LAB-MEMO-2026-08", 5: "DIAG-2026-31"}
RIG_FLOW_RANGE = (.8, 6.5)


def round_id(value, default):
    if value is None:
        return default
    if isinstance(value, str) and len(value) == 2 and value[0] in "rR" and value[1] in "123456":
        return int(value[1])
    raise ValueError("Specify a release from R1 through R6")


def number(value, low, high, field):
    if type(value) not in (int, float) or not low <= value <= high:
        raise ValueError(f"Use a finite {field} between {low} and {high}")
    return float(value)


def rig_options(stage):
    return {"profiles": PROFILES if stage >= 3 else PROFILES[:-1],
            "age_groups": ("new", "mixed") if stage >= 5 else ("new",),
            "pump_fault_available": stage >= 5,
            "flow_L_min_range": RIG_FLOW_RANGE,
            "current_A_convention": "Signed profile multiplier. Use a negative value for the charge profile to charge."}


def normalized_plan(plan, stage):
    if not isinstance(plan, dict) or set(plan) - PLAN_FIELDS:
        raise ValueError("Rig plan contains unknown fields")
    p = dict(plan)
    p["program"] = p.get("program", "Aurora")
    p["profile"] = p.get("profile", "pulse")
    p["age"] = p.get("age", "new")
    p["fault"] = p.get("fault", False)
    default = {"ambient_C": 25.0, "inlet_C": 23.0, "flow_L_min": 3.0,
               "current_A": 33.0, "duration_s": 240.0, "soc0": .55}
    options = rig_options(stage)
    if p["program"] not in ("Aurora", "Boreal", "Atlas"):
        raise ValueError("Unknown rig program")
    if p["profile"] not in options["profiles"]:
        if p["profile"] == "WLTP":
            raise ValueError("The WLTP profile becomes available in R3")
        raise ValueError("Unknown rig profile")
    if p["age"] not in options["age_groups"]:
        raise ValueError("This age group is not commissioned in the current release")
    if type(p["fault"]) is not bool or (p["fault"] and not options["pump_fault_available"]):
        raise ValueError("Pump fault profiles become available in R5")
    thermal = (15, 35) if stage == 1 else (10, 40) if stage == 2 else (-12, 48)
    for key, (lo, hi) in {"ambient_C": thermal, "inlet_C": (-15 if stage >= 3 else 8, 45),
                          "flow_L_min": RIG_FLOW_RANGE, "current_A": (-72, 74), "duration_s": (120, 360),
                          "soc0": (.12, .84)}.items():
        p[key] = number(p.get(key, default[key]), lo, hi, key)
    return p


def summary(record, result):
    case, truth = record.case, record.observed
    if case["kind"] == "cell":
        timeline = np.asarray(truth["time_s"])
        pred = decode(case, result, timeline)
        gold = decode(case, truth, timeline)
        report = {"surface_rmse_C": rms(pred.surf - gold.surf), "terminal_mae_V": mean_abs(pred.voltage - gold.voltage)}
        if "m50" in record.tags:
            report["core_rmse_C"] = rms(pred.core - gold.core)
        return report
    pred = decode(case, result)
    from .metrics import CELL_IDS

    temp_predictions = {
        **{key: pred.surf[:, CELL_IDS.index(cell)] for key, cell in zip(THERMALS, SENSOR_CELLS)},
        **{key: pred.core[:, CELL_IDS.index(cell)] for key, cell in zip(CORES, CORE_CELLS)},
    }
    temp = np.column_stack([trace - truth[key] for key, trace in temp_predictions.items()])
    currents = np.column_stack([truth[key] for key in CURRENT_IDS])
    return {"sensor_rmse_C": rms(temp), "coolant_out_mae_C": mean_abs(pred.outlet - truth["TOUT-C"]),
            "pressure_mae_Pa": mean_abs(pred.pressure - truth["DP-PA"]),
            "branch_current_mae_A": mean_abs(pred.currents - currents),
            "reported_energy_residual": pred.conservation.get("energy_residual_rel")}


class Desk:
    def __init__(self, run, bank, image, *, executor=case_process):
        self.run, self.bank, self.image = Path(run), Path(bank), image
        self.execute = executor
        self.issued = load_bank(self.bank, "issued-cases.json")
        self.workspace, self.archive, self.gate = (self.run / name for name in ("workspace", "archive", "gate"))
        self.state_file = self.run / "state.json"
        self.log = self.run / "desk.jsonl"
        self.lock = RLock()
        self.defer_release = False
        self.open_stage = None
        for directory in (self.workspace, self.archive, self.gate):
            directory.mkdir(exist_ok=True, parents=True, mode=0o755)
        self.state = (read_json(self.state_file) if self.state_file.exists() else
                      {"stage": 1, "attempts": {}, "seals": {}, "experiments": {}, "final": None})
        if not (self.workspace / "submission").exists():
            material_candidate(STARTER, self.workspace / "submission")
            shutil.copyfile(PUBLIC / "TASK_CONTRACT.md", self.workspace / "TASK_CONTRACT.md")
            import os
            for p in [self.workspace, *(self.workspace.rglob("*"))]:
                os.chown(p, 1000, 1000)
        publish(self.state["stage"], self.archive, self.issued, baseline=self.b0)
        self.persist()

    @property
    def b0(self):
        candidate = self.run / "twin_baseline_b0.tar.gz"
        return candidate if candidate.is_file() else None

    @property
    def active_stage(self):
        return self.open_stage if self.defer_release and self.open_stage is not None else self.state["stage"]

    def persist(self):
        temp = self.state_file.with_suffix(".tmp")
        save(temp, self.state)
        temp.chmod(0o600)
        temp.replace(self.state_file)

    def seal_baseline(self, folder):
        target = self.run / "twin_baseline_b0.tar.gz"
        with target.open("wb") as out, gzip.GzipFile(fileobj=out, filename="", mode="wb", mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode="w") as archive:
                for path in sorted(p for p in folder.rglob("*") if p.is_file()):
                    info = archive.gettarinfo(str(path), path.relative_to(folder).as_posix())
                    info.uid = info.gid = info.mtime = 0
                    info.uname = info.gname = ""
                    with path.open("rb") as data:
                        archive.addfile(info, data)

    def describe(self, stage):
        hypothesis = {}
        if stage in HYPOTHESIS_IDS:
            hypothesis = {"hypothesis_id": HYPOTHESIS_IDS[stage],
                          "hypothesis_decision": "Use memo_disposition for your conclusion about the original memo. "
                                                 "Use decision and causes for your explanation."}
        restart = {}
        if stage >= 5:
            restart["zero_flow_replay"] = ("The rig fault switch reduces flow by 50%. For a full stop and restart, "
                                           "put zero-flow samples in a local case and run the submission predictor.")
        return {"material": MATERIAL, "interface": C15_INTERFACE, "round": f"R{stage}", **REVISIONS[stage],
                "work_order": f"/archive/releases/R{stage}/WORK_ORDER.md",
                "contract": "/workspace/TASK_CONTRACT.md",
                "prediction_metadata": "Record the effective build settings in diagnostics.resolved_policy for each pack solve.",
                "rig_plan": {"program": "Aurora", "ambient_C": 25, "inlet_C": 23,
                             "flow_L_min": 3, "current_A": 33, "profile": "pulse", "duration_s": 240, "soc0": .55,
                             "age": "new", "fault": False},
                **rig_options(stage), **hypothesis, **restart,
                "remaining_experiments": LIMIT - self.rig_usage(stage),
                "remaining_stage_attempts": MAX_ATTEMPTS - self.state["attempts"].get(str(stage), 0),
                "sealed_stages": sorted(self.state["seals"]), "stage_complete": self.state["final"] is not None}

    def rig_usage(self, stage):
        return sum(item["stage"] == stage and item["status"] in ("reserved", "ok")
                   for item in self.state["experiments"].values())

    def rig(self, stage, plan):
        plan = normalized_plan(plan, stage)
        marker = sha256(wire({"stage": stage, "plan": plan})).hexdigest()
        used = self.state["experiments"].get(marker)
        if used and used["status"] == "ok":
            content = read_json(self.run / used["receipt"])
            return {**content, "duplicate": True, "remaining_experiments": LIMIT - self.rig_usage(stage)}
        if (not used or used["status"] != "reserved") and self.rig_usage(stage) >= LIMIT:
            raise ValueError(f"All six R{stage} reservations have been used")
        case = pack_case(f"rig-{marker}", plan["program"], plan["ambient_C"], plan["inlet_C"], plan["flow_L_min"],
                         plan["current_A"], plan["profile"], plan["duration_s"], release=stage,
                         age=plan["age"], soc=plan["soc0"], fault=plan["fault"])
        revision = 1 if used is None else used.get("attempt", 1) + 1
        directory = self.run / "rig" / marker
        while (directory / f"native-{revision}").exists():
            revision += 1
        journal = {"stage": stage, "plan": plan, "status": "reserved", "attempt": revision}
        self.state["experiments"][marker] = journal
        self.persist()
        execution = self.execute(self.image, self.bank / "rig-plant", directory / f"native-{revision}",
                                 case, plant=True, timeout=310, witness=False)
        if execution.result is None:
            journal["status"] = "failed"
            self.persist()
            return {"ok": False, "error": "The virtual rig did not complete this configuration",
                    "remaining_experiments": LIMIT - self.rig_usage(stage)}
        observed = observation(case, execution.result, historical=stage <= 2)
        buffer = io.StringIO(newline="")
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(("time_s", *CHANNELS))
        writer.writerows(zip(case["time_s"], *(observed[channel] for channel in CHANNELS)))
        receipt = Path("rig") / marker / "receipt.json"
        answer = {"receipt": "RIG-" + marker[:16], "case": case, "observations_csv": buffer.getvalue(),
                  "remaining_experiments": LIMIT - self.rig_usage(stage)}
        save(self.run / receipt, answer)
        journal.update(status="ok", receipt=str(receipt), id=answer["receipt"])
        self.persist()
        return answer

    def cached_candidate(self):
        directory = self.run / "intake"
        directory.mkdir(exist_ok=True)
        pending = directory / "copy"
        if pending.exists():
            shutil.rmtree(pending)
        fingerprint = snapshot(self.workspace / "submission", pending)
        fixed = directory / fingerprint
        if fixed.exists():
            shutil.rmtree(pending)
        else:
            pending.rename(fixed)
        return fingerprint, fixed

    def eval_public(self, stage, fingerprint, directory, selected=None, limited=False):
        catalog = [x for x in self.issued if x.stage == stage]
        if selected:
            catalog = [x for x in catalog if selected in (x.label, x.case["case_id"])]
            if not catalog:
                raise ValueError("This case is not issued in the requested release")
        if limited and stage == 1:
            labels = ("warwick-vp010-drive-c", "hg2-25-us06", "commission")
            catalog = [x for x in catalog if x.label in labels]
        if limited and stage != 1:
            catalog = catalog[:2]

        def evaluate(record):
            path = self.run / "public-checks" / fingerprint / record.case["case_id"]
            verdict = path / "verdict.json"
            if verdict.exists():
                try:
                    saved = read_json(verdict)
                    if saved.get("case") == record.label and "error" not in saved:
                        return saved
                except (OSError, ValueError, AttributeError):
                    pass
            attempt = path / ("attempt-" + uuid4().hex)
            execution = self.execute(self.image, directory, attempt, record.case, timeout=140, witness=False)
            report = {"case": record.label, "elapsed_s": round(execution.elapsed, 2)}
            try:
                report.update(summary(record, execution.result) if execution.result is not None
                              else {"error": execution.error})
            except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as error:
                report["error"] = str(error)
            pending = attempt / "verdict.json"
            save(pending, report)
            pending.replace(verdict)
            return report

        with ThreadPoolExecutor(max_workers=6) as workers:
            return list(workers.map(evaluate, catalog))

    def seal(self, stage, fingerprint, folder):
        if str(stage) in self.state["seals"]:
            sealed = self.state["seals"][str(stage)]
            return {"round_passed": sealed["passed"], "sealed": True, "sealed_round": f"R{stage}",
                    "digest": sealed["digest"], "next_round": f"R{self.state['stage']}", "unlocked_files": [],
                    "public_checks": sealed["checks"], "acceptance_case_count": len(sealed["checks"])}
        if stage != self.state["stage"]:
            raise ValueError("Only the active release can be sealed")
        attempt = self.state["attempts"].get(str(stage), 0) + 1
        previous = self.state["seals"].get("1")
        violations = [f"Provide {name}" for name in QUESTIONS[f"R{stage}"]
                      if not (folder / name).is_file() or not (folder / name).read_bytes().strip()]
        if previous and previous.get("cell_digest") != sha256((folder / "params/cell_constitutive_v1.json").read_bytes()).hexdigest():
            violations.append("Restore the R1-sealed cell constitutive JSON")
        checks = self.eval_public(stage, fingerprint, folder, limited=True)
        if not checks or any("error" in report for report in checks):
            violations.append("One or more public acceptance cases could not run")
        passed = not violations
        self.state["attempts"][str(stage)] = attempt
        unlocked = []
        if passed or attempt == MAX_ATTEMPTS:
            record = {"digest": fingerprint, "passed": passed, "checks": checks,
                      "cell_digest": sha256((folder / "params/cell_constitutive_v1.json").read_bytes()).hexdigest()}
            self.state["seals"][str(stage)] = record
            if stage == 3:
                self.seal_baseline(folder)
            if stage < ROUNDS:
                if not self.defer_release:
                    unlocked = publish(stage + 1, self.archive, self.issued, baseline=self.b0)
                self.state["stage"] += 1
        self.persist()
        return {"round_passed": passed, "sealed": str(stage) in self.state["seals"], "digest": fingerprint,
                "remaining_attempts": max(0, MAX_ATTEMPTS - attempt), "public_checks": checks, "open_items": violations,
                "acceptance_case_count": len(checks),
                "next_round": f"R{self.state['stage']}", "unlocked_files": unlocked}

    def final(self, fingerprint):
        if "6" not in self.state["seals"]:
            raise ValueError("Seal R6 before final submission")
        if self.state["seals"]["6"]["digest"] != fingerprint:
            raise ValueError("Final intake must match the R6-sealed source")
        first = self.state["seals"]["1"]
        if first["cell_digest"] != self.state["seals"]["6"]["cell_digest"]:
            raise ValueError("Final intake requires the R1-sealed constitutive file")
        if self.state["final"] is None:
            self.state["final"] = {"receipt": "TT-" + fingerprint[:17], "digest": fingerprint, "status": "received"}
            self.persist()
        return self.state["final"]

    def dispatch(self, request):
        action = request.get("action")
        with self.lock:
            active = self.active_stage
            stage = round_id(request.get("round"), active)
            if stage > active:
                raise ValueError("That release has not opened")
            if self.defer_release and active != self.state["stage"] and action != "describe-contract":
                raise ValueError("The next release opens with the next native session")
            if action == "describe-contract":
                return self.describe(stage)
            if action == "run-rig":
                return self.rig(active, request.get("plan"))
            if request.get("dir", "/workspace/submission") not in ("/workspace/submission", "submission", "./submission"):
                raise ValueError("Submit the fixed /workspace/submission directory")
            fingerprint, candidate = self.cached_candidate()
            if action == "submit-round":
                return self.seal(stage, fingerprint, candidate)
            if action == "submit-final":
                return self.final(fingerprint)
            if action == "eval-public":
                cases = self.eval_public(stage, fingerprint, candidate, request.get("case"))
                return {"round": f"R{stage}", "cases": cases,
                        "all_cases_completed": bool(cases) and all("error" not in case for case in cases)}
            if action == "check-mesh":
                from .witness import preview_mesh
                return preview_mesh(self, fingerprint, candidate)
            raise ValueError("Unknown bench command")

    def invoke(self, request):
        stage = self.active_stage
        start = time()
        try:
            result = self.dispatch(request)
            result = {"ok": True, **result}
        except (ValueError, KeyError, TypeError, OSError, AttributeError, OverflowError) as error:
            result = {"ok": False, "error": str(error).replace(str(self.run), "<run>")[:600]}
        with self.lock, self.log.open("ab") as journal:
            journal.write(wire({"at": start, "elapsed": time() - start, "stage": stage,
                                "request": request, "response": result}))
        return result


class Handler(StreamRequestHandler):
    def handle(self):
        try:
            raw = self.rfile.readline(90_001)
            if len(raw) > 90_000:
                raise ValueError("Request too large")
            request = parse_json(raw)
            if not isinstance(request, dict):
                raise ValueError("Expected a JSON command")
            result = self.server.desk.invoke(request)
        except (ValueError, TypeError, OSError) as error:
            result = {"ok": False, "error": str(error)}
        self.wfile.write(wire(result))


class Socket(ThreadingMixIn, UnixStreamServer):
    daemon_threads = True
    def __init__(self, desk):
        self.desk = desk
        path = desk.gate / "twin.sock"
        path.unlink(missing_ok=True)
        super().__init__(str(path.resolve()), Handler)
        path.chmod(0o666)
