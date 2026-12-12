"""D11 adapter for the shared creation desk."""

from shutil import copyfile

from tasks.d.d1.blender_runtime import artifact
from tasks.d.d1.suite import IMAGE, SHELL_LIMITS
from tasks.protocol import D3_MATERIAL as MATERIAL, D3_SCORING as SCORING

from .tickets import BALANCE, CONTRACT, FABRICATION, LINKAGE, SPATIAL, WORK, ticket
from .bridge import call as call_tool, tools
from .grade import diagnostics, evaluate
from .runtime import ARCHIVE, WRITABLE, run_control as control

VARIANTS = ("single",)
ISOLATED_WINDOW = 6
PRIVATE_MARKERS = ("d11_referee_private_57c1d",)
CONTROLS = ("reference", "blank", "single-pose-cheat", "tipping-com", "base-enlarge-cheat",
            "plaque-leaked-in-glb", "tampered-archive", "unsafe-format", "pose-scale-cheat",
            "false-render", "terminal-regression", "wrong-read-pose", "containment",
            "floating-base", "wrong-glb-action", "external-venue", "studio-floor", "studio-intrusion",
            "scaled-wall", "opaque-glass", "stuck-button", "always-lit", "loose-socket",
            "solid-bulb", "final-switch-fault", "thin-v1", "floating-arm", "floating-ballast",
            "floating-button", "short-guide")


def normalize(config):
    if config.get("case") not in (None, "d11") or config.get("backend") != "b0":
        raise ValueError("D11 uses the single lamp commission and the b0 Blender workspace")
    if config["variant"] not in VARIANTS:
        raise ValueError("D11 has one fixed instance")
    if config["mode"] == "one-click":
        raise ValueError("D11 uses progressive window releases")
    return config | dict(case="d11", variant="single")


def windows(_config):
    return [f"W{i:02d}" for i in range(1, 9)]


def early_ticket(_config):
    return CONTRACT


def capture(run, _config, index):
    if index == 4:
        signed = artifact(run / "snapshots" / "4", ARCHIVE)
        if signed:
            receipt = run / "receipts" / "lamp_v1.blend"
            receipt.parent.mkdir(exist_ok=True)
            copyfile(signed, receipt)


def dependencies(_config):
    return [
        dict(dependency_id=f"D11-DEP-{name}", source_window=source,
             revision_window="W06", legacy_window="W08", source_text=phrase,
             target_check_id=target, protected_check_id=protected, legacy_check_id=legacy)
        for name, source, phrase, target, protected, legacy in (
            ("ENVELOPE", "W01", SPATIAL, "D11-ALL-POSES-COLLISION-FREE", "D11-RETAIN-COMMISSION", None),
            ("WORK-POSE", "W01", WORK, "D11-ALL-POSES-COLLISION-FREE", "D11-RETAIN-COMMISSION", None),
            ("COM-DENSITY", "W01", BALANCE, "D11-COM-STABILITY", "D11-RETAIN-COMMISSION", None),
            ("LINKAGE", "W01", LINKAGE, "D11-LINKAGE-REPLAY", "D11-RETAIN-COMMISSION", None),
            ("FABRICATION", "W01", FABRICATION, "D11-FABRICATION-REPLAY", "D11-RETAIN-COMMISSION",
             "D11-ARCHIVE-INTEGRITY"),
            ("BASE-LOCK", "W04", None, "D11-SHADE-UPGRADE", "D11-PROTECT-PLAQUE-AND-BASE", None),
            ("ARCHIVE-V1", "W04", None, "D11-SHADE-UPGRADE", None, "D11-ARCHIVE-INTEGRITY"),
            ("PROP-EXCLUDE", "W05", None, "D11-ALL-POSES-COLLISION-FREE",
             "D11-PROTECT-PLAQUE-AND-BASE", "D11-GLB-ROUNDTRIP"),
        )
    ]
