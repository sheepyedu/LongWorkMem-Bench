"""Exercise the unchanged C10 workstation and emit a bounded readiness receipt."""
import json
from pathlib import Path
import subprocess
import sys
import traceback

from tasks.c10.train.pilot import read, verify
from tasks.c10.train.provider import Train
from tasks.flagship.desk import Workshop

FRAMES = {"pg.py", "desk.py", "artifacts.py", "pilot.py", "provider.py", "deployment.py"}
ERRORS = {
    "CalledProcessError", "BuildStorageError", "FileNotFoundError", "PermissionError",
    "RuntimeError", "TypeError", "ValueError", "KeyError", "OSError", "AssertionError", "CandidateError",
}
DOCKER_ACTIONS = {"run", "exec", "cp", "image", "inspect", "volume", "container"}
CONFIG = Path(sys.argv[1])
ROOT = Path(sys.argv[2])

phase = "frozen_verify"
result = {}
try:
    frozen = read(CONFIG)
    verify(frozen)
    phase = "construct_train"
    provider = Train(frozen["train"], **frozen["clearing"])
    phase = "start_workshop"
    with Workshop("c10", ROOT / "desktop", frozen["images"]["c10"], provider) as desk:
        phase = "deliver_first_window"
        prompt = desk.open(1)
        if not prompt or not (desk.root / "receipts/isolation.json").is_file():
            raise RuntimeError("missing participant-facing readiness receipt")
        phase = "close_workshop"
    result = {"status": "passed", "stage": phase}
except Exception as error:
    kind = type(error).__name__
    result = {"status": "failed", "stage": phase, "exception": kind if kind in ERRORS else "other"}
    approved = [r for r in traceback.extract_tb(error.__traceback__) if Path(r.filename).name in FRAMES]
    if approved:
        frame = approved[-1]
        result["source"] = Path(frame.filename).name
        result["line"] = frame.lineno
    if isinstance(error, subprocess.CalledProcessError) and isinstance(error.cmd, list):
        if len(error.cmd) > 1 and error.cmd[0] == "docker" and error.cmd[1] in DOCKER_ACTIONS:
            result["docker_action"] = error.cmd[1]
        if -255 <= error.returncode <= 255:
            result["child_exit"] = error.returncode
finally:
    temporary = ROOT / "native-workshop-receipt.tmp"
    temporary.write_text(json.dumps(result) + "\n")
    temporary.replace(ROOT / "native-workshop-receipt.json")
if result["status"] != "passed":
    sys.exit(1)
