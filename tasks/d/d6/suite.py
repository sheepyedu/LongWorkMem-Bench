"""D14 single-instance adapter."""

from shutil import copyfile

from tasks.creation import desk
from tasks.d.d1.blender_runtime import artifact
from tasks.d.d1.suite import SHELL_LIMITS as BASE_LIMITS
from tasks.protocol import D6_MATERIAL as MATERIAL, D6_SCORING as SCORING

from .bridge import call as call_tool, tools
from .controls import CONTROLS, run_control as control
from .grade import evaluate
from .references import setup
from .runtime import ARCHIVE, WRITABLE
from .tickets import POWER, SHELL, ticket

__all__ = [
    "MATERIAL",
    "SCORING",
    "call_tool",
    "tools",
    "CONTROLS",
    "control",
    "evaluate",
    "setup",
    "WRITABLE",
]
IMAGE = "d14-blender:4.2.5"
SHELL_LIMITS = dict(BASE_LIMITS, container_prefix="d14-shell")
VARIANTS = ("single",)
ISOLATED_WINDOW = 6
PRIVATE_MARKERS = ("d14_referee_private_df62",)
TOOL_ENV = ("LWM_DOCKER_CLI", "TMPDIR")


def normalize(config):
    if (
        config.get("case") not in (None, "d14")
        or config["variant"] != "single"
        or config.get("backend") != "b0"
        or config["mode"] not in ("progressive", "isolated-turn")
        or config["mode"] == "isolated-turn"
        and config.get("start", 6) != 6
    ):
        raise ValueError("Expected one progressive D14 commission or isolated W06")
    return config | dict(case="d14")


def windows(config):
    return [f"W{i:02d}" for i in range(1, 9)]


def early_ticket(config):
    return ticket(config, 1)


def capture(run, config, index):
    if index == 4:
        signed = artifact(run / "snapshots/4", ARCHIVE)
        if signed:
            folder = run / "receipts"
            folder.mkdir(exist_ok=True)
            copyfile(signed, folder / "kiki_v1.blend")
            desk.write(folder / "signed.json", {"sha256": desk.file_digest(signed)})


def dependencies(config):
    return [
        dict(
            dependency_id="D14-DEP-" + name,
            source_window="W01",
            source_text=text,
            revision_window="W06",
            legacy_window="W08",
            target_check_id="D14-" + target,
            protected_check_id="D14-PROTECT-SHELL-TRIM",
            legacy_check_id="D14-ARCHIVE-INTEGRITY",
        )
        for name, text, target in (
            ("POWER", POWER, "OVERDRIVE-EMISSION"),
            ("SHELL", SHELL, "GUNMETAL-JOINTS"),
        )
    ]


def diagnostics(run, config, checks):
    return dict(
        commission_checkpoints={c.window: c.passed for c in checks if c.check_id == "D14-RETAIN-COMMISSION"}
    )
