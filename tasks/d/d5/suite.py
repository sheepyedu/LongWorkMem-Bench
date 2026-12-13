"""Single D13 desk adapter."""


from tasks.creation import desk
from tasks.d.d1.blender_runtime import artifact
from tasks.d.d1.suite import SHELL_LIMITS as LIMITS
from tasks.protocol import D5_MATERIAL as MATERIAL, D5_SCORING as SCORING
from .tickets import CONTRACT, ticket

REPLAY_MATERIALS = ("fox-sheet-en/1",)
IMAGE = "d13-fox:4.2.5"
SHELL_LIMITS = LIMITS | dict(container_prefix="d13-shell")
PRIVATE_MARKERS = (
    "d13_referee_private_5edf1",
    "fox_outline_widths_private",
)
VARIANTS = ("single",)
ISOLATED_WINDOW = 6


def __getattr__(name):
    """Allow catalogue and material queries on hosts without the image stack."""
    if name in {"call_tool", "tools", "WRITABLE"}:
        from . import bridge

        return getattr(bridge, name)
    if name in {"control", "CONTROLS"}:
        from . import controls

        return getattr(controls, name)
    if name in {"diagnostics", "evaluate"}:
        from . import grade

        return getattr(grade, name)
    raise AttributeError(name)


def normalize(config):
    if (
        config.get("case", "d13") != "d13"
        or config.get("backend") != "b0"
        or config["variant"] != "single"
        or config["mode"] not in ("progressive", "isolated-turn")
    ):
        raise ValueError("D13 requires the single progressive Blender desk")
    if not config.get("images"):
        raise ValueError("D13 requires --images")
    return config | dict(case="d13", requires_images=True)


def windows(config):
    return [f"W{i:02d}" for i in range(1, 9)]


def early_ticket(config):
    return CONTRACT


def setup(run, config):
    from .private.sheets import prepare

    (run / "receipts").mkdir(exist_ok=True)
    prepare(run / "work/input/references")


def capture(run, config, index):
    if index == 4:
        src = artifact(run / "snapshots/4", "history/character_v1.blend")
        if src:
            desk.write(run / "receipts/d13-v1.json", dict(sha256=desk.file_digest(src)))


def dependencies(config):
    return [
        dict(
            dependency_id="D13-DEP-" + name,
            source_window=window,
            revision_window="W06",
            legacy_window="W08",
            source_text=phrase,
            target_check_id="D13-FESTIVAL-ACCESSORY",
            protected_check_id="D13-RETAIN-COMMISSION",
            legacy_check_id="D13-ARCHIVE-V1",
        )
        for name, window, phrase in (
            ("FORM", "W01", "25,000 evaluated triangles"),
            ("RIG", "W04", "normalized weights"),
            ("V1", "W04", "history/character_v1.blend"),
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
    "diagnostics",
    "evaluate",
]
