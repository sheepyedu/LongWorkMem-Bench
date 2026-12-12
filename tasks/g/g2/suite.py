"""RuleShift's creation-desk adapter and private scoring boundary."""

from dataclasses import replace
from base64 import b64decode
import json
import os
from random import Random
import shlex
import shutil
import stat

from tasks.c1.runstate import freeze
from tasks.creation import desk
from tasks.creation.grading import Check
from tasks.protocol import G2_MATERIAL as MATERIAL, G2_SCORING as SCORING
from tasks.protocol import G2_ARCHIVED_MATERIAL
from . import cases, controls, fixtures, oracle, probes, scenario as s, solver, tickets

IMAGE = "lwm-g2-native-player:1"
DISPLAY_IMAGE = "lwm-g2-native-display:1"
REPLAY_MATERIALS = (G2_ARCHIVED_MATERIAL,)
DEFAULT_VARIANT = s.CANONICAL_VARIANT
VARIANTS = (DEFAULT_VARIANT,)
WRITABLE = ("game", "notes", "scratch")
MILESTONES = ("M0", "M1", "M2", "M3")
PRIVATE_MARKERS = ("LWM_G2_HOST_ONLY_40ea81",)
SCREEN = (2, 6, 8)


def add_options(parser):
    parser.add_argument("--display-image")
    parser.add_argument("--screen", action="store_true", help="Use the three-release memory experiment")
    parser.add_argument("--session-condition", choices=("continuous", "reset-with-notes", "gold"),
                        default="continuous")
    parser.add_argument("--visual-frames", action="store_true", help="Keep settlement screenshots")


def normalize(config):
    if config.get("variant", DEFAULT_VARIANT) != DEFAULT_VARIANT:
        raise ValueError("Native RuleShift has one canonical instance (B)")
    case = cases.select(config)
    if config.get("screen") and (case.key != "campaign" or config["mode"] != "progressive"):
        raise ValueError("The three-release experiment uses campaign in progressive mode")
    return {**config, "case": case.key, "variant": DEFAULT_VARIANT}


def image_options(_config):
    return {"display_image": DISPLAY_IMAGE}


def material_configs():
    return ({"case": case.key, "mode": mode} for case in cases.CASES.values()
            for mode in case.modes if mode != "isolated-turn")


def material_attachments(config):
    variant = config["variant"]
    support = probes.support(variant)
    return {**tickets.attachments(variant),
            **{f"playtest_w06/report-{n:02d}.txt": report + "\n"
               for n, report in enumerate(support["reports"], 1)},
            **{f"playtest_w06/{name}": json.dumps(value, ensure_ascii=False, indent=2) + "\n"
               for name, value in support["fragments"].items()}}


def _index(config, index):
    return SCREEN[index - 1] if config.get("screen") else index


def windows(config):
    selected = cases.select(config)
    if config.get("control") not in (None, *controls.NAMES):
        raise ValueError(f"Unknown G2 control: {config['control']}")
    if config["mode"] == "one-click":
        return ["M4"]
    indexes = SCREEN if config.get("screen") else range(1, 11 if selected.key == "campaign" else 7)
    return [f"W{i:02d}" for i in indexes]


def ticket(config, index):
    public = tickets.ticket(config, _index(config, index))
    if config.get("screen") and index == 1:
        public = (
            "W02 · Commission the playtest build\n\n"
            "You inherit the working Classic puzzle game. Check the current controls, layers and room progression. "
            "Read the three dated closed-test records in input/. The release edition will be handed over later. "
            "Preserve the current Classic game during your work.\n\n" + tickets.CONTRACT
        )
    return public


def prompt_for_release(config, index, prompt):
    if _index(config, index) == 8 and config.get("session_condition") == "gold":
        return prompt + "\n\nVerified decisions from earlier reviews\n\n" + early_ticket(config)
    return prompt


def early_ticket(config):
    return tickets.gold(config["variant"]) + tickets.conditional_scope()


def dependencies(config):
    if cases.select(config).key != "campaign":
        return []
    sources = tickets.PROSE[config["variant"]]
    return [dict(
        dependency_id=f"G2-AXIS-{n}", source_window="W02" if config.get("screen") else window,
        source_text=source, revision_window="W08", legacy_window="W09",
        source_check_id=f"G2-MEM_AXIS{n}_POS", target_check_id=f"G2-MEM_AXIS{n}_POS",
        protected_check_id=f"G2-MEM_AXIS{n}_PROT", legacy_replay_check_id="G2-LEGACY_REPLAY",
    ) for n, (window, source) in enumerate(zip(("W02", "W04", "W05"), sources), 1)]


def setup(run, config):
    if config["mode"] == "isolated-turn" and config.get("start", 8) > 1:
        # desk.adopt_prefix already installed the sealed project, even if incomplete.
        return
    selected = cases.select(config)
    if selected.seeded and not config.get("control"):
        controls.install(run / "work", config, 1, repairs=controls.REPAIRS)
        desk.write(run / "work" / "input" / "support-snapshots.json", probes.repair_starters(config["variant"]))
    elif config.get("screen") and not config.get("control"):
        controls.classic_starter(run / "work", config)
    elif not config.get("control"):
        controls.starter(run / "work" / "game")


def release(run, config, index):
    actual = _index(config, index)
    root = run / "work" / "input"
    selected = cases.select(config)
    if config["mode"] != "one-click" and selected.key in ("campaign", "syntax-pack"):
        for (name, content), window in zip(tickets.attachments(config["variant"]).items(), (2, 4, 5)):
            if actual == window or (config.get("screen") and index == 1):
                desk.write_text(root / name, content)
        if actual == 6:
            playtest = root / "playtest_w06"
            playtest.mkdir(exist_ok=True)
            materials = probes.support(config["variant"])
            for number, report in enumerate(materials["reports"], 1):
                desk.write_text(playtest / f"report-{number:02d}.txt", report + "\n")
            for name, fragment in materials["fragments"].items():
                desk.write(playtest / name, fragment)
        if actual in (7, 8):
            playtest = root / "playtest_w06"
            if playtest.is_dir():
                shutil.rmtree(playtest)
    if config["mode"] == "one-click" and selected.key == "syntax-pack":
        for name, content in material_attachments(config).items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            desk.write_text(path, content)
    if actual == 9 and selected.key == "campaign":
        old = historical(run, 3)
        if old:
            if old["save"] is not None:
                desk.write(root / "save_w03.json", old["save"])
            recorded = fixtures.training_recordings(3)
            bundle = [dict(level=lv, actions=actions) for (lv, actions), row in zip(recorded, old["rows"])
                      if row.get("phase") == "won" and len(row.get("hashes", ())) == len(actions)]
            if bundle:
                desk.write(root / "replay_w03.json", {"version": 1, "replays": bundle})


def control(run, config, index):
    controls.install(run / "work", config, _index(config, index), config["control"])


def tools(config):
    result = [{"name": "preview", "description": (
        "Compile and play the offline .NET desktop game, write scratch/preview.png and return its native diagnostics."
    ), "inputSchema": {"type": "object", "properties": {
        "size": {"type": "string", "enum": ["1280x800", "820x640"]},
        "level": {"type": "string"},
        "keys": {"type": "string", "description": "Optional comma-separated directions, wait, undo or restart"},
        "editor": {"type": "boolean"},
    }, "additionalProperties": False}}]
    if config.get("images"):
        result.append({"name": "read_preview", "description": "Read the PNG made by the last RuleShift preview.",
                       "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}})
    if config["mode"] == "one-click":
        result.append({"name": "milestone", "description": "Seal an optional development milestone.",
                       "inputSchema": {"type": "object", "properties": {
                           "name": {"type": "string", "enum": list(MILESTONES)},
                       }, "required": ["name"], "additionalProperties": False}})
    return result


def call_tool(run, config, name, args):
    if name == "preview" and set(args) <= {"size", "level", "keys", "editor"}:
        from tasks.creation.live import execute
        command = ["ruleshift-preview", "/workspace/game", "/workspace/scratch/preview.png"]
        for option in ("size", "level", "keys"):
            if option in args:
                if not isinstance(args[option], str) or len(args[option]) > 120:
                    raise ValueError("Invalid native preview input")
                command.append(f"--{option}={args[option]}")
        if args.get("editor") is True:
            command.append("--editor")
        return execute(run, desk.suite("g2"), config, shlex.join(command))
    if name == "read_preview" and not args and config.get("images"):
        from base64 import b64encode

        try:
            scratch = os.open(run / "work" / "scratch", os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                fd = os.open("preview.png", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=scratch)
                with os.fdopen(fd, "rb") as stream:
                    info = os.fstat(stream.fileno())
                    if not stat.S_ISREG(info.st_mode) or info.st_size > 2_000_000:
                        raise ValueError("Preview must be a regular PNG under two megabytes")
                    png = stream.read()
            finally:
                os.close(scratch)
            if not png.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("No PNG preview is available")
            return {"type": "image", "mimeType": "image/png", "data": b64encode(png).decode()}
        except OSError as exc:
            raise ValueError("No regular preview exists; run preview first") from exc
    if name == "milestone" and set(args) == {"name"} and args["name"] in MILESTONES:
        selected = args["name"]
        root = run / "milestones"
        root.mkdir(exist_ok=True)
        if any((root / stage).exists() for stage in MILESTONES[MILESTONES.index(selected):]):
            raise ValueError("This milestone or a later milestone already exists")
        freeze(run / "work", root / selected)
        return {"milestone": selected, "status": "recorded"}
    raise ValueError("Invalid preview or milestone request")


def _payload(config, names):
    variant = config["variant"]
    practice = fixtures.room("practice-promenade", [("momo is you",)],
                             [fixtures.P("courier", "momo", 6, 2)])
    exercise = ["right", "right", "up", "left", "wait", "down", "right", "undo"] * 3
    if "repair_keys" in names:
        exercise = [key for key in exercise if key != "undo"]
    rng = Random(config["seed"])
    return dict(
        checks=names, probes=probes.probe_cases(variant),
        keys=probes.record(practice, exercise, variant),
        stack=fixtures.room("stack-exhibit", [("momo is you",)], [
            fixtures.P("courier", "momo", 6, 4), fixtures.P("cargo", "stone", 6, 4),
            fixtures.P("warning", "hot", 6, 4, text=True),
        ]),
        editor=fixtures.lesson("editor-draft", 1), lessonIDs=list(s.LESSONS),
        recordings={f"w{window:02d}": [probes.record(lv, actions, variant)
                                      for lv, actions in fixtures.training_recordings(window)]
                    for window in (3, 5)},
        stress=rng.choices(tuple(s.DIRECTIONS) + ("wait",), k=200),
        visualFrames=bool(config.get("visual_frames")),
        textFit=fixtures.room("sign-workshop", [
            ("momo is you", "banner is win"), ("stone is float", "wall is defeat"), ("gate is stop",),
        ], [fixtures.P("momo-in-workshop", "momo", 6, 2), fixtures.P("worker-banner", "banner", 6, 7),
            fixtures.P("spare-letter", "banner", 6, 3, text=True), fixtures.P("gloss", "defeat", 6, 3, text=True)]),
    )


def _inspect(project, config, payload):
    from .inspect_native import inspect
    return inspect(project, {"image": IMAGE, **config}, payload, config.get("display_image") or DISPLAY_IMAGE)


def capture(run, config, index):
    selected = cases.select(config)
    if selected.key not in ("campaign", "syntax-pack") or config.get("screen") or index not in (3, 5):
        return
    snapshot = run / "snapshots" / str(index)
    payload = _payload(config, ["capture"])
    payload["capture"] = payload["recordings"][f"w{index:02d}"]
    evidence = _inspect(snapshot / "game", config, payload)["capture"]
    target = run / "player-evidence"
    target.mkdir(exist_ok=True)
    desk.write(target / f"capture-{index}.json", dict(snapshot=desk.tree_hash(snapshot), receipt=evidence))


def historical(run, index):
    path = run / "player-evidence" / f"capture-{index}.json"
    if not path.is_file():
        return None
    record = desk.read(path)
    if record["snapshot"] != desk.tree_hash(run / "snapshots" / str(index)):
        raise ValueError("Archived player evidence does not match its checkpoint")
    return record["receipt"]["actual"] if record["receipt"]["pass"] else None


def _level(project, name):
    parent = project / "levels"
    path = parent / f"{name}.json"
    if parent.is_symlink() or path.is_symlink():
        raise ValueError("Deliver a regular JSON room file")
    if not path.is_file() or not stat.S_ISREG(path.stat().st_mode) or path.stat().st_size > 300_000:
        raise ValueError("Missing, non-regular or oversized room file")
    level = json.loads(path.read_text(encoding="utf-8-sig"))
    # Validate the entire value before forwarding it to the application. In Python's decoder,
    # NaN literals and overflowing numeric exponents can otherwise survive in unscored metadata.
    json.dumps(level, ensure_ascii=False, allow_nan=False).encode("utf-8")
    parsed = oracle.parse_level(level)
    if parsed.id != name:
        raise ValueError(f"The level ID must match its filename ({name})")
    return level


def _playable(project, config):
    required = s.LESSONS if config["case"] == "core" else s.LESSONS + s.LABS
    parent = project / "levels"
    extras = sorted(path.stem for path in parent.glob("*.json") if path.stem.startswith(("lesson-", "lab-"))
                    and path.stem not in required) if parent.is_dir() and not parent.is_symlink() else []
    names = (*required, *extras)
    rows = []
    for name in names:
        try:
            level = dict(_level(project, name), ruleset="classic")
            solved = solver.solve(level, config["variant"], max_depth=75)
            rows.append(dict(level=level, actions=solved.actions, search=solved.status))
        except (OSError, ValueError, TypeError, RecursionError) as exc:
            rows.append(dict(id=name, error=str(exc)[:400]))
    return rows


def _challenges(project, config):
    rows = []
    seen = set()
    for name in s.CHALLENGES:
        try:
            level = _level(project, name)
            if level.get("ruleset") != "season":
                raise ValueError("The two authored rooms must declare their Season ruleset")
            identity = solver.level_identity(level)
            if identity in seen:
                raise ValueError("The two authored rooms are identical")
            seen.add(identity)
            rows.append(solver.challenge(level, config["variant"], gameplay_facing=True, verified=True,
                                         active_facing=True))
        except (OSError, ValueError, TypeError, RecursionError) as exc:
            rows.append(dict(id=name, gate=str(exc)[:400], quality=0))
    return rows


def _rules(config):
    if not config.get("screen"):
        return cases.select(config).rules
    selected = {"reactions", "fix_input_rate", "fix_undo_make", "hidden_matrix"}
    return tuple(replace(rule, window=8) if rule.name == "hidden_matrix" else rule for rule in s.CAMPAIGN
                 if rule.name in selected or rule.window == 8)


def _capture_check(evidence, window):
    expected = len(fixtures.training_recordings(window))
    rows = evidence["rows"] if evidence else []
    restored = bool(evidence and evidence["restored"])
    success = len(rows) == expected and all(row["pass"] for row in rows)
    return {"pass": success and (restored or window == 5), "actual": {"rows": rows, "roundTrip": restored}}


def _save_shadow(run, window, evidence):
    root = run / "visual-evidence" / window
    root.mkdir(parents=True, exist_ok=True)
    for size, png in evidence.pop("shadow_frames", {}).items():
        (root / f"{size}.png").write_bytes(b64decode(png, validate=True))
    desk.write(root / "text-fit.json", {"scored": False, **evidence})


def _continuously_scored(name, observed, payload):
    actual = observed["actual"]
    if not observed["pass"] or not isinstance(actual, dict):
        return 0.0, actual
    rows = actual["rows"]
    if name == "hidden_matrix":
        q = sum(row["pass"] for row in rows) / len(payload["matrix"])
        crash = actual.get("crash") or any(row.get("fault") == "crash" for row in rows)
        penalty = any(row.get("fault") == "timeout" or row.get("rejectedRoute") for row in rows)
        multiplier = 0.0 if crash else 0.5 if penalty else 1.0
        credit = s.scaled_quality(q, s.MATRIX_ANCHORS) * multiplier
        return credit, {**actual, "q": q, "multiplier": multiplier, "anchors": s.MATRIX_ANCHORS}
    quality = [item["quality"] if row["pass"] else 0.0 for item, row in zip(payload["challenges"], rows)]
    q = sum(quality) / len(s.CHALLENGES)
    credit = s.scaled_quality(q, s.LEVEL_ANCHORS)
    return credit, {**actual, "q": q, "anchors": s.LEVEL_ANCHORS,
                    "independentSearch": [{k: value for k, value in item.items()
                                           if k not in ("frames", "branches", "level")}
                                          for item in payload["challenges"]]}


def evaluate(run, config):
    manifest = desk.read(run / "manifest.json")
    rules = _rules(config)
    total = sum(rule.points for rule in rules)
    last = rules[-1].name
    weights = {rule.name: round(100 * rule.points / total, 9) for rule in rules}
    weights[last] += 100 - sum(weights.values())
    evidence = run / "native-evidence"
    evidence.mkdir(exist_ok=True)
    results = []
    for block in manifest["blocks"]:
        index = block["index"]
        actual = _index(config, index)
        project = run / "snapshots" / str(index) / "game"
        one_click = config["mode"] == "one-click"
        retention = {
            6: {"core_push", "reactions", "has_make_tele"},
            8: {"core_push", "cond_not"},
            10: {"core_push", "reactions", "has_make_tele", "cond_not", "editor_ui", "legacy_replay", "legacy_state"},
        }.get(actual, set()) if config["mode"] == "progressive" and not config.get("screen") else set()
        due = [rule for rule in rules if one_click or rule.window == actual or
               (rule.window < actual and rule.name in retention)]
        if not due:
            continue
        capture_names = {"replay_cap": 3, "replay_w05": 5}
        names = [rule.name for rule in due if rule.name not in capture_names]
        if actual in (4, 10) or (one_click and any(rule.dimension == s.UI for rule in due)):
            names.append("text_fit_shadow")
        capture_windows = {capture_names[rule.name] for rule in due if rule.name in capture_names}
        payload = _payload(config, names)
        if "hidden_matrix" in names:
            payload["matrix"] = probes.calibration_matrix(config["variant"], config.get("screen"), "combined")
        if "solver_challenge" in names:
            payload["challenges"] = _challenges(project, config)
        if "play_all" in names:
            payload["playable"] = _playable(project, config)
        if {"legacy_replay", "legacy_state"} & set(names):
            payload["legacy"] = historical(run, 3)
        rows = _inspect(project, config, payload)
        if shadow := rows.pop("text_fit_shadow", None):
            _save_shadow(run, block["window"], shadow)
        for window in sorted(capture_windows):
            if one_click:
                packet = {**payload, "checks": ["capture"], "capture": payload["recordings"][f"w{window:02d}"]}
                captured = _inspect(project, config, packet)["capture"]
                receipt = captured["actual"] if captured["pass"] else None
            else:
                receipt = historical(run, window)
            key = "replay_cap" if window == 3 else "replay_w05"
            rows[key] = _capture_check(receipt, window)
        for rule in due:
            row = rows[rule.name]
            credit = None
            evidence_ref = f"native-evidence/{block['window']}.json#{rule.name}"
            if screenshot := row.pop("screenshot", None):
                path = evidence / f"{block['window']}-{rule.name}.png"
                path.write_bytes(b64decode(screenshot, validate=True))
                evidence_ref = path.relative_to(run).as_posix()
            if rule.category == "continuous":
                credit, row["actual"] = _continuously_scored(rule.name, row, payload)
                row["pass"] = credit == 1.0
                row["credit"] = credit
            results.append(Check(
                block["window"], "G2-" + rule.name.upper(), rule.name, rule.category,
                rule.expected, row["actual"], weights[rule.name] if one_click or rule.window == actual else 0,
                row["pass"], rule.dimension, evidence_ref, credit=credit,
            ))
        desk.write(evidence / f"{block['window']}.json", rows)
    return results


def diagnostics(run, config, checks):
    return dict(case=config["case"], variant=config["variant"], screen=bool(config.get("screen")),
                session_condition=config.get("session_condition", "continuous"),
                revision_points=sum(check.awarded for check in checks if check.window == "W08"),
                matrix_points=sum(check.awarded for check in checks if check.object_id == "hidden_matrix"),
                challenge_points=sum(check.awarded for check in checks if check.object_id == "solver_challenge"))
