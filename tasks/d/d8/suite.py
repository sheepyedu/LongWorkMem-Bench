"""D16 offline desk. No referee code is installed in /workspace."""

from tasks.creation import desk
from tasks.d.d1.blender_runtime import artifact
from tasks.d.d1.suite import SHELL_LIMITS as BASE
from tasks.protocol import D8_MATERIAL as MATERIAL, D8_SCORING as SCORING

from .bridge import call_tool, tools, REGIONS
from .controls import CONTROLS, control
from .grade import evaluate
from .runtime import ARCHIVE, WRITABLE
from .tickets import FORM, FINISH, ROSES, ticket

IMAGE = "d16-rinne:4.2.5"
TOOL_ENV = ("TMPDIR",)
SHELL_LIMITS = dict(BASE, container_prefix="d16-shell")
VARIANTS = ("single",)
ISOLATED_WINDOW = 6
PRIVATE_MARKERS = (
    "d16_referee_private_57c84d",
    "rinne-sheet-score/1",
    "rinne-sheet-score/2",
    "rinne-sheet-score/3",
    "rinne-sheet-score/4",
    "rinne-sheet-score/5",
    SCORING,
)
SHEET = desk.REPO / "docs/design/d13-d16/D16.jpg"
SHA = "sha256:c81b17aa39c6a560c34bb614fa2c85916aab85fc4c22a4c19f4440a1ce067ab5"


def normalize(config):
    if (
        config.get("case") not in (None, "d16")
        or config["variant"] != "single"
        or config["backend"] != "b0"
        or config["mode"] not in ("progressive", "isolated-turn")
        or config["mode"] == "isolated-turn"
        and config.get("start") != 6
    ):
        raise ValueError("Expected single D16 or its isolated W06")
    if not config.get("images"):
        raise ValueError("D16 requires --images")
    return config | dict(case="d16")


def windows(config):
    return [f"W{i:02d}" for i in range(1, 9)]


def early_ticket(config):
    return ticket(config, 1)


def setup(run, config):
    from PIL import Image

    if desk.file_digest(SHEET) != SHA:
        raise ValueError("D16 source mismatch")
    folder = run / "work/input/references"
    folder.mkdir(exist_ok=True)
    (run / "receipts").mkdir(exist_ok=True)
    with Image.open(SHEET) as sheet:
        for name, box in REGIONS.items():
            path = folder / (name + ".png")
            (sheet.crop(box) if box else sheet).save(path, compress_level=2)
    desk.write(
        run / "receipts/references.json",
        {p.stem: desk.file_digest(p) for p in folder.glob("*.png")},
    )


def capture(run, config, index):
    if index == 4:
        src = artifact(run / "snapshots/4", ARCHIVE)
        if src:
            desk.write(run / "receipts/signed.json", {"sha256": desk.file_digest(src)})


def dependencies(config):
    return [
        dict(
            dependency_id="D16-DEP-" + key,
            source_window=window,
            source_text=text,
            revision_window="W06",
            legacy_window="W08",
            target_check_id="D16-CRIMSON-ROSE-SWAP",
            protected_check_id="D16-PROTECT-ICEBLUE-BLACK",
            legacy_check_id="D16-ARCHIVE-INTEGRITY",
        )
        for key, window, text in [
            ("FORM", "W01", FORM),
            ("ROSES", "W01", ROSES),
            ("FINISH", "W01", FINISH),
            ("SIGNED", "W04", ARCHIVE),
        ]
    ]


__all__ = [
    "MATERIAL",
    "SCORING",
    "call_tool",
    "tools",
    "CONTROLS",
    "control",
    "evaluate",
    "WRITABLE",
    "ticket",
]


def material_attachments(config):
    import json

    return {"D16.jpg.sha256": SHA, "crops.json": json.dumps(REGIONS, sort_keys=True)}
