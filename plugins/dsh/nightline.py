"""Optional Nightline transport. The official desk owns each handover and grade."""

from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from tasks.c5 import desk, run as c5_run, scenario
from tasks.c5.grade import grade

from .runner import DshEvidence, run


SHIFTS = len(scenario.TICKETS)


def image_id():
    image = subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", scenario.IMAGE],
        text=True, timeout=30,
    ).strip()
    if not re.fullmatch("sha256:[0-9a-f]{64}", image):
        raise ValueError("Expected the immutable Nightline image ID")
    return image


def start(root, route, *, effort=None, max_tokens=None, stop_after=SHIFTS):
    if not 1 <= stop_after <= SHIFTS:
        raise ValueError("Invalid Nightline shift limit")
    image = image_id()
    desk.init(root)
    work = root / "work"

    def dispatch(name, args):
        if name != "nightline_shell" or args.keys() != {"command"} or not isinstance(args["command"], str):
            raise ValueError("Invalid Nightline command arguments")
        return c5_run.execute(work, args["command"], image=image)

    def play(turn):
        for shift in range(1, stop_after + 1):
            c5_run.handover(work, shift, image=image)
            turn(shift, (work / "input/ticket.txt").read_text(encoding="utf-8"))
            desk.seal(root)

    run(root, play, context=c5_run.CONTEXT, specs=c5_run.SPECS, dispatch=dispatch, route=route,
        effort=effort, max_tokens=max_tokens,
        metadata=dict(task="c5", taskVersion=scenario.VERSION, image=image, shifts=SHIFTS, stopAfter=stop_after))


def records(root):
    record = scenario.read(root / "dsh/run.json")
    manifest = scenario.read(root / "manifest.json")
    if (record["task"] != "c5" or record["taskVersion"] != scenario.VERSION
            or manifest["version"] != scenario.VERSION or record["shifts"] != SHIFTS
            or type(manifest["sealed"]) is not int or not 0 <= manifest["sealed"] <= SHIFTS):
        raise ValueError("Incompatible Nightline run")
    return record, manifest


def replay(root, *, verify=False):
    record, manifest = records(root)
    if (record["status"] != "complete" or record["stopAfter"] != SHIFTS
            or manifest["sealed"] != SHIFTS or manifest["turn"] != SHIFTS):
        raise ValueError("Nightline replay requires eight sealed shifts")
    image = record["image"]
    if not re.fullmatch("sha256:[0-9a-f]{64}", image):
        raise ValueError("Missing immutable image ID")
    evidence = DshEvidence(root)
    session = record["sessionId"]
    keys = {(session, i, i) for i in range(1, SHIFTS + 1)}
    if not session or set(evidence.event_index) != keys or set(evidence.call_index) - keys:
        raise ValueError("Unexpected Nightline session or attempt")
    with TemporaryDirectory() as tmp:
        for shift in range(1, SHIFTS + 1):
            scenario.packets(Path(tmp), shift)
            prompt = (Path(tmp) / "input/ticket.txt").read_text(encoding="utf-8")
            if (root / "snapshots" / str(shift) / "input/ticket.txt").read_text(encoding="utf-8") != prompt:
                raise ValueError(f"Changed Nightline ticket at shift {shift}")
            evidence.verify_turn(shift, session, prompt, c5_run.SPECS, attempt=shift)
    scored = grade(root, image)
    if verify and grade(root, image) != scored:
        raise ValueError("Nightline regrade differs")
    return scored
