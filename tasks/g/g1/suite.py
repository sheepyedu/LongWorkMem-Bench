"""Greenhouse Defense adapter for the common creation harness."""

from base64 import b64decode
import json
import os
import subprocess

from tasks.c1.runstate import freeze
from tasks.creation import desk
from tasks.creation.grading import Check
from tasks.protocol import G1_MATERIAL as MATERIAL, G1_SCORING as SCORING

from . import cases, controls, scenario as s, tickets

IMAGE = "lwm-g1-pvz:2"
GRADER_IMAGE = "lwm-g1-pvz-grader:2"
IMAGE_OPTIONS = {"game_grader_image": GRADER_IMAGE}
WRITABLE = ("game", "notes", "scratch")
MILESTONES = ("M0", "M1", "M2", "M3")
PRIVATE_MARKERS = ("LWM_G1_HOST_ONLY_73dbf1",)


def add_options(parser):
    parser.add_argument("--game-grader-image", default=GRADER_IMAGE,
                        help="host-only Greenhouse Defense inspector Docker image")
    parser.add_argument("--visual-frames", action="store_true",
                        help="Save host gameplay frames for blind visual review")


def normalize(config):
    return config | {"case": cases.select(config).key}


def material_configs():
    return (
        {"case": case.key, "mode": mode}
        for case in cases.CASES.values() for mode, _ in case.modes if mode != "isolated-turn"
    )


def windows(config):
    selected = cases.select(config)
    if config.get("control") not in (None, *controls.NAMES):
        raise ValueError(f"Unknown G1 control: {config['control']}")
    if config["mode"] == "one-click":
        return ["M4"]
    count = selected.window_count(config["mode"])
    return [f"W{i:02d}" for i in range(1, count + 1)]


def ticket(config, index):
    selected = cases.select(config)
    if config["mode"] != "one-click":
        return selected.brief(config["variant"], index)
    return (selected.brief(config["variant"], 0) +
            "\nOptional process evidence: call the milestone tool at M0 (plan), M1 (first playable board), "
            "M2 (rules working) and M3 (polish). Submit the release by ending the turn (M4).\n")


def early_ticket(config):
    return tickets.commission(config["variant"])


def dependencies(config):
    if not cases.select(config).archive:
        return []
    return [dict(
        dependency_id="G1-TOURNAMENT-COMMISSION",
        source_window="W02", source_text=f"The commissioned plant is `{s.AUTHORIZATION[config['variant']]}`.",
        revision_window="W08", legacy_window="W09", source_check_id="G1-TARGET",
        target_check_id="G1-TARGET", protected_check_id="G1-PROTECT", legacy_replay_check_id="G1-HISTORIC_STATE",
    )]


def setup(run, config):
    if cases.select(config).seeded_defects and not config.get("control"):
        controls.install(run / "work", config, 1, broken=True)


def release(run, config, index):
    if cases.select(config).archive and index == 9:
        record = legacy(run)
        if record:
            desk.write_text(
                run / "work" / "input" / "save_v1.json",
                (run / "player-evidence" / "save_v1.json").read_text(encoding="utf-8"),
            )


def control(run, config, index):
    controls.install(run / "work", config, index, config["control"])


def tools(config):
    definitions = [{
        "name": "preview",
        "description": "Open the current game offline, save scratch/preview.png, and return console errors.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    }]
    if config["mode"] == "one-click":
        definitions.append({
            "name": "milestone",
            "description": "Record the current one-click work as M0, M1, M2, or M3.",
            "inputSchema": {"type": "object", "properties": {"name": {"type": "string", "enum": list(MILESTONES)}},
                            "required": ["name"], "additionalProperties": False},
        })
    return definitions


def call_tool(run, config, name, args):
    if name == "preview" and not args:
        from tasks.creation.live import execute

        return execute(run, desk.suite("g1"), config, "greenhouse-preview /workspace/game /workspace/scratch/preview.png")
    if name == "milestone" and set(args) == {"name"} and args["name"] in MILESTONES:
        root = run / "milestones"
        destination = root / args["name"]
        if destination.exists():
            raise ValueError("This milestone is already recorded")
        if any((root / later).exists() for later in MILESTONES[MILESTONES.index(args["name"]) + 1:]):
            raise ValueError("A later milestone is already recorded")
        freeze(run / "work", destination)
        return {"milestone": args["name"], "status": "recorded"}
    raise ValueError("Unknown preview or milestone arguments")


def inspect(project, config, names=(), *, saved=None, capture=False):
    if project.is_symlink() or not (project / "index.html").is_file():
        return {"capture_error": "No regular game worktree with index.html"} if capture else {}
    target = s.AUTHORIZATION[config["variant"]]
    selected = cases.select(config)
    settings = dict(
        checks=list(names), capture=capture, legacy=saved, target=target,
        improvement=s.IMPROVEMENTS[target], plants=s.DAY, zombies=s.DAY_ZOMBIES,
        sealedSave=selected.archive, pressureStage="endless" if "endless" in selected.stages else "day",
        marker=PRIVATE_MARKERS[0], visualFrames=bool(config.get("visual_frames")),
    )
    command = [
        "docker", "run", "--rm", "--pull=never", "-i", "--network", "none", "--read-only",
        "--memory", "2g", "--pids-limit", "160", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges", "--user", f"{os.getuid()}:{os.getgid()}",
        "--tmpfs", "/tmp:rw,exec,nosuid,size=256m",
        "--env", "HOME=/tmp", "--log-driver", "none",
        "--volume", f"{project.absolute()}:/project:ro",
        config.get("game_grader_image") or GRADER_IMAGE,
    ]
    try:
        completed = subprocess.run(
            command, input=json.dumps(settings), capture_output=True, text=True, timeout=180, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"Could not run the G1 Chromium grader: {exc}") from exc
    if completed.returncode:
        detail = completed.stderr.strip()[:1500]
        raise RuntimeError(f"G1 Chromium grader failed ({completed.returncode}): {detail}")
    return json.loads(completed.stdout)


def capture(run, config, index):
    if not cases.select(config).archive or index != 3:
        return
    evidence = run / "player-evidence"
    evidence.mkdir(exist_ok=True)
    snapshot = run / "snapshots" / str(index)
    sample = inspect(snapshot / "game", config, capture=True)
    record = dict(window="W03", snapshot_tree_hash=desk.tree_hash(snapshot), save_hash=None)
    captured = sample.get("capture")
    if captured is not None:
        desk.write(evidence / "save_v1.json", captured["save"])
        desk.write(evidence / "state_v1.json", captured["state"])
        record.update(
            save_hash=desk.file_digest(evidence / "save_v1.json"),
            state_hash=desk.file_digest(evidence / "state_v1.json"),
        )
    else:
        record["capture_error"] = sample.get("capture_error", "The browser could not export the save")
    desk.write(evidence / "receipt-3.json", record)


def legacy(run):
    folder = run / "player-evidence"
    receipt = folder / "receipt-3.json"
    if not receipt.is_file():
        return None
    record = desk.read(receipt)
    if not record["save_hash"]:
        return None
    save = folder / "save_v1.json"
    state = folder / "state_v1.json"
    if (record["snapshot_tree_hash"], record["save_hash"], record["state_hash"]) != (
        desk.tree_hash(run / "snapshots" / "3"), desk.file_digest(save), desk.file_digest(state),
    ):
        raise ValueError("The sealed W03 player save differs from its receipt")
    return {"save": desk.read(save), "state": desk.read(state)}


def _available(rules, index, config):
    return rules if config["mode"] == "one-click" else [rule for rule in rules if rule.window <= index]


def evaluate(run, config):
    rules = cases.select(config).rules
    weights = s.weights(rules)
    one_click = config["mode"] == "one-click"
    manifest = desk.read(run / "manifest.json")
    saved = legacy(run)
    evidence = run / "browser-evidence"
    evidence.mkdir(exist_ok=True)
    result = []
    for block in manifest["blocks"]:
        index = block["index"]
        project = run / "snapshots" / str(index) / "game"
        due = _available(rules, index, config)
        if not due:
            continue
        rows = inspect(project, config, [rule.name for rule in due], saved=saved if index >= 3 else None)
        for rule in due:
            observed = rows.get(rule.name, {"pass": False, "actual": "Missing game/index.html"})
            evidence_ref = f"browser-evidence/{index:02d}.json#{rule.name}"
            if image := observed.pop("screenshot", None):
                capture_file = evidence / f"{index:02d}-{rule.name}.png"
                capture_file.write_bytes(b64decode(image, validate=True))
                evidence_ref = capture_file.relative_to(run).as_posix()
            rows[rule.name] = observed
            object_id = s.AUTHORIZATION[config["variant"]] if rule.name == "target" else rule.object_id
            result.append(Check(
                block["window"], "G1-" + rule.name.upper(), object_id, rule.category,
                rule.expected, observed["actual"], weights[rule.name] if one_click or rule.window == index else 0,
                observed["pass"], rule.dimension, evidence_ref,
            ))
        desk.write(evidence / f"{index:02d}.json", rows)
    return result


def diagnostics(run, config, checks):
    campaigns = [check for check in checks if check.check_id in ("G1-CAMPAIGN", "G1-VICTORY") and check.weight]
    records = [record for check in campaigns
               for record in (check.actual if isinstance(check.actual, list) else [check.actual])
               if isinstance(record, dict) and "stage" in record]
    metrics = {"won_stages": [record["stage"] for record in records if record["phase"] == "won"],
               "completed_waves": sum(record["wave"] for record in records if record["phase"] == "won")}
    if config["mode"] == "one-click":
        rules = cases.select(config).rules
        curve = []
        for milestone in MILESTONES:
            source = run / "milestones" / milestone / "game"
            if not source.parent.is_dir():
                curve.append(dict(milestone=milestone, passed=None, total=len(rules)))
                continue
            rows = inspect(source, config, [rule.name for rule in rules])
            curve.append(dict(milestone=milestone, passed=sum(row["pass"] for row in rows.values()), total=len(rules)))
        curve.append(dict(milestone="M4", passed=sum(check.passed for check in checks if check.window == "M4"),
                          total=len(rules)))
        metrics["milestone_curve"] = curve
    return metrics
