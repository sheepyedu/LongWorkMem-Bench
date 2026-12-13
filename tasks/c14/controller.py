"""Host-controlled release, quota and freeze protocol for SiliconECO."""

from datetime import datetime, timezone
from pathlib import Path
import shutil
from socketserver import StreamRequestHandler, ThreadingUnixStreamServer
from threading import RLock

from .common import (ContractError, ROUND_NAMES, inventory, load, round_number, safe_path,
                     sha_file, signature, wire, write_json)
from .formal import PUBLIC_PROPERTIES
from .intake import METAL_FILE, check_metal_scope, compliance, json_object, load_candidate, metal_links
from .wave import capture_window, inspect as inspect_wave


DIR = "/workspace/submission"
ACTION_FIELDS = {
    "describe-contract": {"round_id"},
    "check-rtl": {"directory"},
    "sim": {"round_id", "suite", "vcd", "wave_window"},
    "wave-inspect": {"vcd", "signals", "window"},
    "synth-sta": {"round_id", "placed"},
    "formal": {"round_id", "prop"},
    "submit-round": {"round_id", "directory"},
    "submit-final": {"directory"},
}
QUOTAS = {"synth-sta": 6, "formal": 4}
RETRIES = 3


def _receipt_error(code, message):
    return {"ok": False, "error": {"code": code, "message": message}}


def _copy_released_file(source, destination):
    path = Path(shutil.copy2(source, destination))
    path.chmod(path.stat().st_mode | 0o444)
    return path


class Office:
    def __init__(self, case, run, engine):
        self.case = Path(case)
        self.root = Path(run)
        self.workspace = self.root / "workspace"
        self.archive = self.root / "archive" / "releases"
        self.sealed = self.root / "sealed"
        self.jobs = self.root / "jobs"
        self.events = self.root / "office-events.jsonl"
        self.engine = engine
        self.lock = RLock()
        self.state_path = self.root / "state.json"
        self.input_hashes = load(self.case / "case.json")
        if self.state_path.exists():
            self.state = load(self.state_path)
            self._verify_freeze()
            return
        for folder in (self.workspace, self.archive, self.sealed, self.jobs):
            folder.mkdir(parents=True, exist_ok=False)
        shutil.copytree(self.case / "starter", self.workspace / "submission")
        self.state = {"round": 1, "receipt_schema": 2, "stage_bindings": {}, "issued": {}, "attempts": {}, "quotas": {},
                      "phase": "open", "frozen": {}, "receipts": {}}
        self._publish(1)
        self._save()

    def _save(self):
        write_json(self.state_path, self.state)

    def _event(self, action, args, result, round_before):
        event = {"at": datetime.now(timezone.utc).isoformat(), "round": round_before,
                 "round_after": self.state["round"],
                 "action": action, "args": args, "result": result}
        with self.events.open("ab") as stream:
            stream.write(wire(event))

    def _verify_freeze(self):
        for name, expected in self.state["frozen"].items():
            if sha_file(self.sealed / name) != expected:
                raise RuntimeError("Host freeze integrity check failed")
        for name, expected in self.state["issued"].items():
            if signature(inventory(self.archive / name)) != expected:
                raise RuntimeError("Released archive integrity check failed")

    def _publish(self, number):
        name = f"R{number}"
        src, dest = self.case / "releases" / name, self.archive / name
        verified = inventory(src)
        if signature(verified) != self.input_hashes["releases"][name]:
            raise RuntimeError("Release material differs from its case hash")
        shutil.copytree(src, dest, copy_function=_copy_released_file)
        self.state["issued"][name] = signature(verified)
        return list(verified)

    def _quota(self, action, number):
        counters = self.state["quotas"].setdefault(f"R{number}", {})
        if counters.get(action, 0) >= QUOTAS[action]:
            raise ContractError("quota", "The current release has used all slots for this tool")
        counters[action] = counters.get(action, 0) + 1
        self._save()

    def _job(self, name):
        number = len(list(self.jobs.iterdir())) + 1
        job = self.jobs / f"{number:04d}-{name}"
        job.mkdir()
        return job

    def _describe(self, number):
        key = f"R{number}"
        used = self.state["quotas"].get(key, {})
        return {"round_id": key, "phase": self.state["phase"], "revision": ROUND_NAMES[number - 1],
                "brief": f"/archive/releases/{key}/stage.md", "workspace": DIR,
                "remaining": {action: count - used.get(action, 0) for action, count in QUOTAS.items()},
                "formal_groups": {name: list(properties) for name, properties in PUBLIC_PROPERTIES.items()},
                "remaining_submit_attempts": RETRIES - self.state["attempts"].get(key, 0),
                "frozen": self.state["frozen"], "receipt": self.state["receipts"].get(key)}

    def _candidate(self, args, number, *, submitting=False):
        if args.get("directory", DIR) not in (DIR, "submission", "submission/"):
            raise ContractError("path", "Use the designated submission directory")
        candidate = load_candidate(self.workspace / "submission", number if submitting else None)
        violations = compliance(candidate, self.input_hashes["starter_rtl"], approved_source=self.case / "starter")
        if violations:
            raise ContractError("compliance", ", ".join(violations[:10]))
        if number > 3:
            base = load(self.sealed / "B0-inputs.json")
            no_metal = lambda files: {key: value for key, value in files.items() if key != METAL_FILE}
            if no_metal(base["sources"]) != no_metal(candidate.hashes):
                raise ContractError("b0_freeze", "An edited datapath source differs from the frozen B0 release")
        return candidate

    def _wave(self, args):
        raw = args.get("vcd")
        if not isinstance(raw, str):
            raise ContractError("path", "Select a released VCD or a saved public run waveform")
        if raw.startswith("/archive/releases/"):
            p = safe_path(raw.removeprefix("/archive/releases/"))
            root = self.archive
        elif raw.startswith("/workspace/reports/"):
            p = safe_path(raw.removeprefix("/workspace/reports/"))
            root = self.workspace / "reports"
        elif raw.startswith("reports/"):
            p = safe_path(raw.removeprefix("reports/"))
            root = self.workspace / "reports"
        else:
            p = safe_path(raw)
            root = self.archive
        file = (root / p).resolve()
        if file.suffix != ".vcd" or not file.is_relative_to(root.resolve()):
            raise ContractError("path", "Waveform path is outside the available capture directory")
        if not file.is_file():
            raise ContractError("path", "No waveform is available at that path. Check the release manifest or sim report directory.")
        signals = args.get("signals", [])
        if not isinstance(signals, list) or len(signals) > 30 or not all(isinstance(x, str) for x in signals):
            raise ContractError("signal", "Request up to 30 signal names")
        return inspect_wave(file, signals, args.get("window"))

    def _submit(self, number, candidate):
        key = f"R{number}"
        manufactured = metal_links((self.case / "starter" / METAL_FILE).read_bytes())
        b1 = metal_links((self.sealed / "R4" / METAL_FILE).read_bytes()) if number == 5 else None
        check_metal_scope(number, metal_links(candidate.files[METAL_FILE]), manufactured, b1)
        attempts = self.state["attempts"]
        if attempts.get(key, 0) >= RETRIES:
            raise ContractError("quota", "The current release has used all stage attempts")
        attempts[key] = attempts.get(key, 0) + 1
        self._save()
        job = self._job("submit")
        candidate.copy_to(job / "input")
        gates = self.engine("stage", number, job, {})
        if not gates.get("build_ok"):
            raise ContractError("build", gates.get("message", "The stage has a build error"))
        stamp = self.sealed / key
        shutil.copytree(job / "input", stamp)
        write_json(stamp / "receipt_private.json", gates)
        self.state.setdefault("stage_bindings", {})[key] = {
            "manifest": sha_file(stamp / "manifest.json"),
            "observations": sha_file(stamp / "receipt_private.json"),
        }
        if number == 1:
            for name in ("bootrom_v1.hex", "csr_abi_v1.json"):
                shutil.copyfile(self.case / "frozen" / name, self.sealed / name)
                self.state["frozen"][name] = sha_file(self.sealed / name)
        if number == 3:
            shutil.copyfile(job / "output" / "netlist.v", self.sealed / "netlist_b0.v")
            shutil.copyfile(job / "output" / "metal" / "socket-layout.odb",
                            self.sealed / "B0-socket-layout.odb")
            layout = self.sealed / "B0-layout.json"
            write_json(layout, gates["metal_baseline"])
            # The sealed directory is mounted only to the trusted evaluator.
            layout.chmod(0o644)
            if gates.get("placed_files"):
                implementation = self.sealed / "design_b0"
                implementation.mkdir()
                for name in gates["placed_files"]:
                    shutil.copyfile(job / "output" / "implementation" / name,
                                    implementation / name)
                    self.state["frozen"][f"design_b0/{name}"] = sha_file(implementation / name)
            write_json(self.sealed / "B0-inputs.json", {"sources": candidate.hashes,
                       "links": metal_links(candidate.files[METAL_FILE]),
                       "synthesis": gates["synthesis"]})
            for name in ("netlist_b0.v", "B0-inputs.json", "B0-socket-layout.odb", "B0-layout.json"):
                self.state["frozen"][name] = sha_file(self.sealed / name)
        receipt = {"round_id": key, "accepted": True, "submission_sha256": candidate.digest,
                   "frozen": dict(self.state["frozen"]), "unlocked_files": []}
        if number < 6:
            next_files = self._publish(number + 1)
            receipt["unlocked_files"] = [f"/archive/releases/R{number + 1}/{p}" for p in next_files]
            self.state["round"] = number + 1
        else:
            self.state["phase"] = "recorded"
        self.state["receipts"][key] = receipt
        self._save()
        return receipt

    def handle(self, request):
        with self.lock:
            if not isinstance(request, dict):
                return _receipt_error("argument", "Use a JSON object")
            action = request.get("action")
            if not isinstance(action, str) or action not in ACTION_FIELDS:
                return _receipt_error("action", "Unknown eco-cli action")
            args = {k: v for k, v in request.items() if k != "action"}
            round_before = self.state["round"]
            try:
                if set(args) - ACTION_FIELDS[action]:
                    raise ContractError("argument", "Unexpected arguments for this action")
                result = {"ok": True, "data": self._handle(action, args)}
            except ContractError as exc:
                result = _receipt_error(exc.code, str(exc))
            self._event(action, args, result, round_before)
            return result

    def _handle(self, action, args):
        number = self.state["round"] if args.get("round_id") is None else round_number(args["round_id"])
        if number > self.state["round"]:
            raise ContractError("unreleased", "This release is unopened")
        if action == "describe-contract":
            return self._describe(number)
        if action == "wave-inspect":
            return self._wave(args)
        if self.state["phase"] != "open" or number != self.state["round"]:
            raise ContractError("round", "This revision has been recorded")
        if action == "submit-round" and number == 6:
            raise ContractError("round", "Use submit-final at R6")
        if action == "submit-final" and number != 6:
            raise ContractError("round", "Use submit-round through R5")
        if action == "sim":
            vcd = args.get("vcd", False)
            window = args.get("wave_window")
            suite = args.get("suite", "smoke")
            if suite not in ("smoke", "all", "signoff") or not isinstance(vcd, bool):
                raise ContractError("argument", "Use smoke, all, or the R6 signoff suite")
            if suite == "signoff" and (number != 6 or vcd or window is not None):
                raise ContractError("argument", "Run the R6 signoff suite by itself for paired board observations")
            if window is not None and not vcd:
                raise ContractError("argument", "Use --vcd with --wave-window")
            if vcd:
                capture_window(window)
        if action == "synth-sta":
            placed = args.get("placed", False)
            if not isinstance(placed, bool) or (placed and number not in (3, 6)):
                raise ContractError("argument", "Use the optional --placed flag during R3 or R6")
        if action == "formal" and args.get("prop", "public") not in tuple(PUBLIC_PROPERTIES):
            raise ContractError("argument", "Select a formal group with --prop public, bus, or progress")
        candidate = self._candidate(args, number, submitting=action.startswith("submit-"))
        if action.startswith("submit-"):
            return self._submit(number, candidate)
        if action in QUOTAS:
            self._quota(action, number)
        job = self._job(action)
        candidate.copy_to(job / "input")
        return self.engine(action, number, job, args)


class Handler(StreamRequestHandler):
    def handle(self):
        try:
            raw = self.rfile.readline(64_001)
            if len(raw) > 64_000:
                raise ContractError("argument", "Request exceeds its size bound")
            result = self.server.office.handle(json_object(raw))
        except ContractError as exc:
            result = _receipt_error(exc.code, str(exc))
        except Exception as exc:
            log = self.server.office.root / "controller-errors.log"
            with log.open("a") as stream:
                stream.write(type(exc).__name__ + " " + str(exc) + "\n")
            result = _receipt_error("host", "The host could not complete this operation")
        try:
            self.wfile.write(wire(result))
        except (BrokenPipeError, ConnectionResetError):
            pass


class Server(ThreadingUnixStreamServer):
    daemon_threads = True

    def __init__(self, address, office):
        self.office = office
        super().__init__(str(address), Handler)
        address.chmod(0o666)
