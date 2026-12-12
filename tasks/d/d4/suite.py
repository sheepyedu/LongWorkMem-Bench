"""Single-instance D12 creation adapter."""
from shutil import copyfile

from tasks.creation import desk
from tasks.d.d1.blender_runtime import artifact
from tasks.d.d1.suite import SHELL_LIMITS as BASE_LIMITS
from tasks.protocol import D4_MATERIAL as MATERIAL, D4_SCORING as SCORING

from .blender_mcp_bridge import call as call_tool, tools
from .controls import CONTROLS, run_control as control
from .grade import evaluate
from .runtime import ARCHIVE, WRITABLE
from .tickets import HIDDEN, MASTER, MATTE, ticket

IMAGE = "d12-blender:4.2.5"
SHELL_LIMITS = dict(BASE_LIMITS, container_prefix="d12-shell")
VARIANTS = ("single",)
ISOLATED_WINDOW = 8
PRIVATE_MARKERS = ("d12_referee_private_b54fa78",)


def normalize(config):
    if (config.get("case") not in (None, "d12") or config["variant"] != "single"
            or config.get("backend") != "b0" or config["mode"] not in ("progressive", "isolated-turn")
            or config["mode"] == "isolated-turn" and config.get("start", 8) != 8):
        raise ValueError("D12 supports one progressive b0 commission or its isolated W08")
    return config | dict(case="d12")


def windows(_config):
    return [f"W{i:02d}" for i in range(1, 11)]


def early_ticket(config):
    return ticket(config, 1)


def capture(run, _config, index):
    if index == 4:
        signed = artifact(run / "snapshots/4", ARCHIVE)
        if signed:
            folder = run / "receipts"
            folder.mkdir(exist_ok=True)
            copyfile(signed, folder / "series_v1.blend")
            desk.write(folder / "signed.json", {"sha256": desk.file_digest(signed)})


def dependencies(_config):
    return [dict(dependency_id=f"D12-DEP-{name}", source_window="W01", source_text=text,
                 revision_window=window, legacy_window="W10", target_check_id="D12-" + target,
                 protected_check_id="D12-PROTECT-" + protect, legacy_check_id="D12-ARCHIVE-INTEGRITY")
            for name, text, window, target, protect in (
                ("GLAZE", MASTER, "W06", "BATCH-GLAZE-UPDATE", "EXEMPT-MATTE"),
                ("EXEMPT", MATTE, "W08", "EXEMPT-HEAD-YAW", "UNTARGETED"),
                ("CHASE", HIDDEN, "W08", "SCOPED-RING-ROLLBACK", "HIDDEN-FINISH"))]
