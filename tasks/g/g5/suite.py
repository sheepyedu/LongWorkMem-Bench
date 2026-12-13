"""Single-edition G5 adapter for the shared creation desk."""

import shutil, subprocess, uuid
import tempfile
from tasks.creation import desk
from tasks.protocol import G5_MATERIAL as MATERIAL, G5_SCORING as SCORING
from . import controls
from .controls import control
from .tickets import OFFLINE, attachments, ticket

__all__ = ["MATERIAL", "SCORING", "control", "evaluate", "windows", "ticket"]
IMAGE = "g5-cindercrypt:1"
REPLAY_MATERIALS = ("cindercrypt-en/1",)
VARIANTS = ("single",)
WRITABLE = ("game", "dist")
PRIVATE_MARKERS = (
    "CC-HIDDEN_BUILD_MATRIX",
    "CC-PLAYER_BOT_GAUNTLET",
    "CC-ENGINE_25HZ_PERF",
    "G5_PRIVATE_90c2",
)


def normalize(config):
    if (
        config.get("mode") != "progressive"
        or config.get("case", "campaign") != "campaign"
        or config.get("variant", "single") != "single"
    ):
        raise ValueError("Only the fixed progressive campaign is available")
    if config.get("control") not in (None, *controls.NAMES):
        raise ValueError("Unknown control")
    return config | dict(case="campaign", variant="single")


def windows(config):
    return [f"W{i:02}" for i in range(1, 19)]


def dependencies(config):
    links = [
        (4, "active weakening", "LOOT_AFFIX", "MEM_SUNDER", "MEM_KEEP_D2"),
        (2, "substitutes slot", "BREAKPOINTS", "MEM_SNAPSHOT", "MEM_KEEP_D2"),
        (5, "original single-occupant life", "4CLASSES_36", "MEM_CE_STATIC", "MEM_KEEP_D2"),
        (7, "exact socket count", "UNIQUES_SETS", "MEM_RUNEWORDS", "MEM_KEEP_D2"),
        (11, "rotating inbox", "MERC_AURA", "MEM_ANTI_BUGS", "MEM_KEEP_D2"),
        (5, "Ship v05", "4CLASSES_36", "REPLAY_V10", "HC_PERMADEATH"),
    ]
    return [
        dict(
            dependency_id=f"G5-{i}",
            source_window=f"W{n:02}",
            source_text=s,
            revision_window="W16" if i < 6 else "W17",
            legacy_window="W17",
            source_check_id="CC-" + src,
            target_check_id="CC-" + target,
            protected_check_id="CC-" + protect,
            legacy_replay_check_id="CC-REPLAY_V05",
        )
        for i, (n, s, src, target, protect) in enumerate(links, 1)
    ]


def material_attachments(config):
    return {
        **{k: v for i in range(1, 19) for k, v in attachments(i).items()},
        **{k: (OFFLINE / k).read_text() for k in ("Cargo.toml", "Cargo.lock", "config.toml")},
    }


def setup(run, config):
    game = run / "work/game"
    for s in ("src", ".cargo", "g5-target"):
        (game / s).mkdir(exist_ok=True)
    for k in ("Cargo.toml", "Cargo.lock", "config.toml"):
        shutil.copyfile(OFFLINE / k, (game / ".cargo" if k == "config.toml" else game) / k)
    (run / "g5-cache").mkdir()


def release(run, config, index):
    inputs = run / "work/input"
    if index in (12, 15):
        old = inputs / f"telemetry_w{index - 1}"
        if old.exists():
            shutil.rmtree(old)
    for name, content in attachments(index).items():
        path = inputs / name
        path.parent.mkdir(exist_ok=True)
        desk.write_text(path, content)
    if index == 17:
        from . import history

        history.release(run)


def capture(run, config, index):
    from . import history

    if index in history.GENERATIONS:
        history.capture(run, index, config["image"])
    if index == 15:
        from .performance import JOBS
        from .eval_driver import session

        folder = run / "player-evidence"
        folder.mkdir(exist_ok=True)
        try:
            with session(run / "snapshots/15", config["image"]) as c:
                c.start()
                seed, ticks = JOBS[0]
                got = c.rpc("stress_dungeon", seed=seed, ticks=ticks, timeout=70)
                rec = {k: got.get(k) for k in ("hits", "updates", "hash", "loot", "ticks")}
        except Exception as exc:
            rec = {"failure": type(exc).__name__}
        desk.write(folder / "g5-load.json", rec)


def execute(run, config, command):
    if not isinstance(command, str) or not 0 < len(command) <= 100000:
        return dict(status=1, output="Invalid shell command")
    work = (run / "work").resolve()
    name = "g5-desk-" + uuid.uuid4().hex[:16]
    args = [
        "docker",
        "run",
        "--rm",
        "--pull=never",
        "--name",
        name,
        "--network=none",
        "--read-only",
        "--memory",
        "3g",
        "--pids-limit",
        "192",
        "--tmpfs",
        "/tmp:rw,nosuid,nodev,size=384m",
        "-e",
        "HOME=/workspace/notes",
        "-v",
        f"{work}:/workspace:ro",
        "-w",
        "/workspace",
    ]
    for folder in (*WRITABLE, "notes", "scratch"):
        path = work / folder
        if path.is_symlink() or not path.is_dir():
            raise ValueError("Invalid directory")
        args += ["-v", f"{path}:/workspace/{folder}:rw"]
    args += [
        "-v",
        f"{run.resolve()}/g5-cache:/workspace/game/g5-target:rw",
        config["image"],
        "/bin/sh",
        "-c",
        command,
    ]
    with tempfile.TemporaryFile(prefix="g5-output-") as out:
        try:
            rc = subprocess.run(args, stdin=-3, stdout=out, stderr=-2, timeout=180).returncode
        except subprocess.TimeoutExpired:
            subprocess.run(["docker", "rm", "-f", name], stdout=-3, stderr=-3, timeout=20)
            rc = 124
        n = out.tell()
        out.seek(0)
        text = out.read(24000).decode("utf8", "replace")
        if n > 24000:
            text += f"\n[Showing 24000 of {n} bytes. Save long output and read in sections.]"
        if rc == 125 and text.startswith("docker:"):
            raise RuntimeError("Cannot start offline desk")
        return dict(status=rc, output=text)


def evaluate(run, config):
    from .rubric import evaluate

    return evaluate(run, config)
