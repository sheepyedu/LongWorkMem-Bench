"""Single-instance D15 creation adapter."""

from shutil import copyfile

from tasks.creation import desk
from tasks.d.d1.blender_runtime import artifact
from tasks.d.d1.suite import SHELL_LIMITS as BASE_LIMITS
from tasks.protocol import D7_MATERIAL as MATERIAL, D7_SCORING as SCORING

from .blender_mcp_bridge import call as call_tool, tools
from .controls import CONTROLS, run_control as control
from .grade import evaluate
from .runtime import ARCHIVE, WRITABLE
from .tickets import LAYER, SIZE, ticket

IMAGE = "d15-blender:4.2.5"
SHELL_LIMITS = dict(BASE_LIMITS, container_prefix="d15-shell")
VARIANTS = ("single",)
ISOLATED_WINDOW = 6
PRIVATE_MARKERS = ("d15_referee_private_b54fa78",)


def normalize(config):
    if (
        config.get("case") not in (None, "d15")
        or config["variant"] != "single"
        or config.get("backend") != "b0"
        or config["mode"] not in ("progressive", "isolated-turn")
        or config["mode"] == "isolated-turn"
        and config.get("start", 6) != 6
    ):
        raise ValueError(
            "D15 supports one progressive b0 commission or its isolated W06"
        )
    if not config.get("images"):
        raise ValueError("The sheet-driven commission requires --images")
    return config | dict(case="d15")


def windows(_config):
    return [f"W{i:02d}" for i in range(1, 9)]


def early_ticket(config):
    return ticket(config, 1)


def capture(run, _config, index):
    if index == 4:
        signed = artifact(run / "snapshots/4", ARCHIVE)
        if signed:
            folder = run / "receipts"
            folder.mkdir(exist_ok=True)
            copyfile(signed, folder / "yukino_v1.blend")
            desk.write(folder / "signed.json", {"sha256": desk.file_digest(signed)})


def setup(run, config):
    from .reference import prepare

    if config.get("images"):
        prepare(run / "work/input/references")


def dependencies(_config):
    return [
        dict(
            dependency_id="D15-DEP-" + name,
            source_window=source,
            source_text=text,
            revision_window="W06",
            legacy_window="W08",
            target_check_id="D15-CAPE-OFF-BODICE",
            protected_check_id="D15-RETAIN-COMMISSION",
            legacy_check_id="D15-ARCHIVE-INTEGRITY",
        )
        for name, source, text in (
            ("SIZE", "W01", SIZE),
            ("LAYER", "W01", LAYER),
            ("V1", "W04", "history/yukino_v1.blend"),
        )
    ]


__all__ = [
    "MATERIAL",
    "SCORING",
    "ticket",
    "call_tool",
    "tools",
    "WRITABLE",
    "control",
    "CONTROLS",
    "evaluate",
]
