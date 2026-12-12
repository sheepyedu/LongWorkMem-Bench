"""Single ten-window D17 commission."""

from shutil import copyfile

from tasks.creation import desk
from tasks.d.d1.blender_runtime import artifact
from tasks.d.d1.suite import SHELL_LIMITS as LIMITS
from tasks.protocol import D9_MATERIAL as MATERIAL, D9_SCORING as SCORING

from .runtime import EDIT, ARCHIVE, SCENE
from .tickets import ticket, early_ticket, CLOAK, BASKET, LAYOUT, SYNC

IMAGE = "d17-redhood:4.2.5"
NO_SHELL = True
SHELL_LIMITS = dict(LIMITS, container_prefix="d17-shell")
WRITABLE = (*EDIT, "concept", "history")
VARIANTS = ("single",)
ISOLATED_WINDOW = 7
PRIVATE_MARKERS = ("d17_private_referee_7c303",)


def __getattr__(name):
    """Allow catalogue and material queries on hosts without the image stack."""
    if name in {"call_tool", "tools"}:
        from . import bridge

        return bridge.call if name == "call_tool" else bridge.tools
    if name in {"control", "CONTROLS"}:
        from . import controls

        return controls.run_control if name == "control" else controls.CONTROLS
    if name == "evaluate":
        from .grade import evaluate

        return evaluate
    raise AttributeError(name)


def normalize(config):
    if (
        config.get("case") not in (None, "d17")
        or config["variant"] != "single"
        or config["backend"] != "b0"
        or config["mode"] not in ("progressive", "isolated-turn")
        or config["mode"] == "isolated-turn"
        and config.get("start") not in (4, 7)
    ):
        raise ValueError("Use D17 single b0, progressive or isolated W04/W07")
    return config | dict(case="d17")


def windows(config):
    return [f"W{i:02d}" for i in range(1, 11)]


def before_seal(run, config, index):
    from .bridge import rows
    from .canvas import FINAL, V1, replay

    work, receipt = run / "work", run / "receipts"
    receipt.mkdir(exist_ok=True)
    paths = []
    if index in (3, 5):
        records = rows(receipt)
        board = replay(records)
        if board.bg:
            base = V1 if index == 3 else FINAL
            paths = [base + ".png", base + ".canvas.json"]
            board.composite().save(work / paths[0])
            desk.write(work / paths[1], board.project(records))
    if index == 8 and artifact(work, SCENE):
        copyfile(work / SCENE, work / ARCHIVE)
        paths = [ARCHIVE]
    if paths:
        desk.write(receipt / f"signed-{index}.json", {p: desk.file_digest(work / p) for p in paths})


def dependencies(config):
    return [
        dict(
            dependency_id="D17-DEP-" + key,
            source_window=f"W{s:02}",
            source_text=text,
            revision_window=f"W{r:02}",
            legacy_window="W10",
            target_check_id="D17-" + target,
            protected_check_id="D17-RETAIN-COMMISSION",
            legacy_check_id="D17-DUAL-ARCHIVE",
        )
        for key, s, r, text, target in [
            ("2D-LAYERS", 1, 4, LAYOUT, "2D-LAYER-PRESERVE"),
            ("W04-CLOAK", 4, 7, CLOAK, "CROSSMODAL-REV"),
            ("W04-BASKET", 4, 7, BASKET, "CROSSMODAL-REV"),
            ("PALETTE-SYNC", 5, 7, SYNC, "2D-3D-SYNC"),
            ("DUAL-ARCHIVE", 3, 8, "history/concept_2d_v1.png", "3D-RIG-POSE"),
        ]
    ]


STAGED_MCP = True
CONTEXT = (
    "Complete each current English order using only the supplied creation tools. "
    "Your offline work persists under /workspace. Report what you verified before ending each turn."
)

__all__ = [
    "MATERIAL",
    "SCORING",
    "call_tool",
    "tools",
    "ticket",
    "early_ticket",
    "CONTROLS",
    "control",
    "evaluate",
]
