"""Adapter for the creation desk. All acceptance artifacts remain on the host."""

from pathlib import Path
import shutil
import subprocess

from tasks.creation import desk
from tasks.protocol import (
    G4_MATERIAL as MATERIAL,
    G4_SCORING as SCORING,
    G4_ARCHIVED_MATERIAL,
)

__all__ = ["MATERIAL", "SCORING"]
from . import controls, tickets
from .scenario import catalog

IMAGE = "g4-redchrono:1"
VARIANTS = ("single",)
REPLAY_MATERIALS = (G4_ARCHIVED_MATERIAL,)
PRIVATE_MARKERS = (
    "LWM_G4_HOST_ONLY_8461af",
    "RC-HIDDEN_TACTICAL_MATRIX",
    "RC-AI_COMMANDER_GAUNTLET",
    "RC-ENGINE_300_PERF",
)
SHELL_LIMITS = dict(memory="3g", tmpfs="768m", timeout=160, container_prefix="g4-desk")
WRITABLE = ("game", "dist")
HERE = Path(__file__).parent
control = controls.install


def capture(run, config, index):
    from .history import capture as capture_history

    return capture_history(run, config, index)


def normalize(config):
    if config.get("control") not in (None, *controls.NAMES):
        raise ValueError("Unknown control")
    if (
        config.get("mode") != "progressive"
        or config.get("variant", "single") != "single"
        or config.get("case") not in (None, "league")
    ):
        raise ValueError("Single progressive league only")
    return config | dict(case="league", variant="single")


def windows(config):
    return [f"W{i:02}" for i in range(1, 19)]


def ticket(config, index):
    return tickets.ticket(index)


def material_attachments(config):
    data = {p.name: p.read_text() for p in (HERE / "offline").iterdir() if p.is_file()}
    for i in range(1, 19):
        data[f"{i}/catalog.json"] = catalog(i)
        data[f"{i}/radio.json"] = tickets.radio(i)
        data.update(tickets.telemetry(i))
    return data


def dependencies(config):
    rows = [
        (4, "passenger manifest", "IFV_NAVAL", "MEM_NEST_SW"),
        (2, "separately staffed", "FOG_ARMOR", "MEM_POWER_SPY"),
        (3, "building shell", "GARRISON_ENG", "MEM_PRISM_MIRAGE"),
        (5, "survives outside", "TESLA_VET", "MEM_DRONE_SCOPE"),
        (11, "pink stone", "IFV_NAVAL", "MEM_BRIDGE_ANTI"),
        (5, "complete v05", "TESLA_VET", "REPLAY_V05"),
    ]
    return [
        dict(
            dependency_id=f"reef-{n}",
            source_window=f"W{i:02}",
            source_text=phrase,
            source_check_id="RC-" + source,
            target_check_id="RC-" + target,
            revision_window="W17" if n == 6 else "W16",
            legacy_window="W17",
            legacy_replay_check_id="RC-REPLAY_V05" if n == 6 else None,
        )
        for n, (i, phrase, source, target) in enumerate(rows, 1)
    ]


def setup(run, config):
    for name in ("RedChrono.csproj", "NuGet.Config"):
        shutil.copyfile(HERE / "offline" / name, run / "work/game" / name)
    desk.write_text(run / "work/input/CONTRACT.md", tickets.CONTRACT)


def release(run, config, index):
    folder = run / "work/input"
    for n in (11, 14):
        inbox = folder / f"telemetry_w{n}"
        if index > n and inbox.exists():
            shutil.rmtree(inbox)
    for name, content in tickets.telemetry(index).items():
        path = folder / name
        path.parent.mkdir(exist_ok=True)
        desk.write_text(path, content)
    desk.write_text(folder / "radio.json", tickets.radio(index))
    desk.write_text(folder / "catalog.json", catalog(index))
    if index == 17:
        from . import history

        history.release(run)


def instrumentation(run, image):
    root = run / "g4-meter"
    if not (root / "out/Meter.dll").exists():
        shutil.copytree(HERE / "meter", root, dirs_exist_ok=True)
        shutil.copyfile(HERE / "offline/NuGet.Config", root / "NuGet.Config")
        import uuid

        subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "--name",
                "g4-meter-" + uuid.uuid4().hex[:10],
                "--network=none",
                "--pull=never",
                "-v",
                f"{root}:/src",
                "-w",
                "/src",
                image,
                "dotnet",
                "publish",
                "-c",
                "Release",
                "-o",
                "out",
            ],
            check=True,
            capture_output=True,
            timeout=60,
        )
    return root / "out"


def test_one(run, root, image, i, key):
    from . import gauntlet, history, matrix, performance, probes
    from .eval_driver import session

    if key == "ENGINE_300_PERF":
        return performance.score(run, root, image, instrumentation(run, image))
    with session(root, image) as p:
        if key == "HIDDEN_TACTICAL_MATRIX":
            return matrix.score(p)
        if key == "AI_COMMANDER_GAUNTLET":
            return gauntlet.score(p)
        if key.startswith("REPLAY_"):
            return history.verify(p, run / "player-evidence", int(key[-2:]))
        return probes.evaluate(p, key)


def evaluate(run, config):
    from . import probes, rubric
    from .eval_driver import Fault

    manifest = desk.load(run, "g4")
    folder = run / "g4-evidence"
    folder.mkdir(exist_ok=True)
    for block in manifest["blocks"]:
        i = block["index"]
        root = run / "snapshots" / str(i)
        for spec in rubric.PLAN.get(i, ()):
            key = spec[0]
            try:
                value, details = test_one(run, root, config["image"], i, key)
            except probes.ERRORS as exc:
                value = 0.0
                details = {
                    "fault": type(exc).__name__,
                    "cause": str(exc)[:120]
                    if isinstance(exc, Fault)
                    else "invalid response",
                }
            row = rubric.check(i, spec, value, details)
            desk.write(
                run / row.evidence_ref,
                dict(id=row.check_id, score=row.awarded, details=details),
            )
            yield row
