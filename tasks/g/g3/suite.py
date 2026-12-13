"""ThunderWing adapter for the creation desk."""

import io
import shutil
from base64 import b64encode

from tasks.creation import desk
from tasks.protocol import G3_MATERIAL as MATERIAL
from tasks.protocol import G3_SCORING as SCORING

from . import controls
from .controls import control
from .chart import STEPS, PORTS, chapter, name, seal
from .tickets import OFFLINE, TELEMETRY, ticket

__all__ = ["MATERIAL", "SCORING", "ticket", "control", "windows", "evaluate"]

IMAGE = "g3-thunderwing:1"
VARIANTS = ("single",)
WRITABLE = ("game", "dist")
PRIVATE_MARKERS = ("G3_PRIVATE_41fbbd", "G3-PILOT_GAUNTLET", "G3-ENGINE_PERF_GC")


def normalize(config):
    if config.get("variant", "single") != "single" or config.get("case", "campaign") != "campaign":
        raise ValueError("Only the fixed campaign is available")
    if config.get("mode") != "progressive":
        raise ValueError("Run the complete progressive campaign")
    if config.get("control") not in (None, *controls.NAMES):
        raise ValueError("Unknown control")
    return config | dict(case="campaign", variant="single")


def windows(config):
    return [name(index) for index in range(1, len(PORTS) + 1)]


def dependencies(config):
    links = [
        (2, "Aegis restores", "LOADOUT_SYS", "MEM_SCOPE_DIFF", "MEM_WINGMAN"),
        (3, "Breaking a mount", "BOSS_PARTS", "MEM_PHASE_GATE", "MEM_PART_WAVE"),
        (6, "little buddy", "FIX_CORRUPT", "MEM_ANTI_EXPLOIT", "MEM_KEEP_TECH"),
        (3, "Customers keep classic", "REPLAY_CAP", "LEGACY_REPLAY", "LEGACY_STATE"),
    ]
    return [
        dict(
            dependency_id=f"TW-{n}",
            source_window=name(seal(idx - 1) + 1),
            source_text=text,
            revision_window="W09" if n == 4 else "W08",
            legacy_window="W09",
            source_check_id="G3-" + src,
            target_check_id="G3-" + target,
            protected_check_id="G3-" + protect,
            legacy_replay_check_id="G3-LEGACY_REPLAY",
        )
        for n, (idx, text, src, target, protect) in enumerate(links, 1)
    ]


def material_attachments(config):
    return {
        f"offline/{p.name}": p.read_text() for p in sorted(OFFLINE.iterdir()) if p.is_file()
    } | {f"telemetry_w06/{name}": body for name, body in TELEMETRY.items()}


def setup(run, config):
    for src in OFFLINE.iterdir():
        sub = "game" if src.suffix in (".Config", ".csproj") else "input"
        shutil.copyfile(src, run / "work" / sub / src.name)


def release(run, config, index):
    if (index - 1) % STEPS:
        return
    index = chapter(index)
    inputs = run / "work/input"
    folder = inputs / "telemetry_w06"
    if index == 6:
        folder.mkdir(exist_ok=True)
        for name, body in TELEMETRY.items():
            desk.write_text(folder / name, body)
    if index == 7 and folder.exists():
        shutil.rmtree(folder)
    if index == 9:
        for name in ("save_w03.json", "replay_w03.json"):
            record = run / f"sealed-evidence/{seal(3)}/player-evidence" / name
            if record.is_file():
                shutil.copyfile(record, inputs / name)


def capture(run, config, index):
    from . import eval_driver
    from .flights import capture as capture_flight

    if index % STEPS:
        return
    index = chapter(index)
    capture_flight(run, config, index)
    if index == 7:
        from .performance import JOBS

        # Preserve a non-scoring feasibility witness for the commissioning window.
        try:
            with eval_driver.session(run / f"snapshots/{seal(7)}", config["image"]) as c:
                c.start(ruleset="classic")
                req, expected = JOBS[1]
                result = c.rpc("stress_bench", timeout=65, **req)
                receipt = {
                    "correct": expected.items() <= result.items(),
                    "hash": str(result.get("hash", ""))[:64],
                }
        except Exception as exc:
            receipt = {"correct": False, "error": type(exc).__name__}
        folder = run / "player-evidence"
        folder.mkdir(exist_ok=True)
        desk.write(folder / "stress_w07.json", receipt)


def tools(config):
    return [
        dict(
            name="preview",
            description="Run the published --preview CLI. Save scratch/preview.png and return the image or a palette summary. Use stage 1..3 and frames 0..3600.",
            inputSchema=dict(
                type="object",
                properties=dict(
                    stage=dict(type="integer", minimum=1, maximum=3),
                    frames=dict(type="integer", minimum=0, maximum=3600),
                ),
                required=["stage", "frames"],
                additionalProperties=False,
            ),
        )
    ]


def call_tool(run, config, name, args):
    from PIL import Image
    from . import eval_driver

    stage, frames = args["stage"], args["frames"]
    if (
        type(stage) is not int
        or type(frames) is not int
        or not (1 <= stage <= 3 and 0 <= frames <= 3600)
    ):
        raise ValueError("bad preview range")
    try:
        raw = eval_driver.preview(run / "work", config["image"], stage, frames)
        path = run / "work/scratch/preview.png"
        path.unlink(missing_ok=True)
        path.write_bytes(raw)
        if config.get("images"):
            return dict(type="image", mimeType="image/png", data=b64encode(raw).decode())
        im = Image.open(io.BytesIO(raw))
        return dict(
            status=0, path="scratch/preview.png", size=im.size, colors=len(im.getcolors(480 * 640))
        )
    except Exception:
        return dict(
            status=1,
            error="Preview unavailable. Run --preview in desk_shell to inspect diagnostics.",
        )


def evaluate(run, config):
    from .rubric import evaluate

    return evaluate(run, config)
