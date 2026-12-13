"""Construct real editable control submissions, using the public renderer."""
from tasks.d.d1.blender_runtime import NO_SCENE, artifact

from .runtime import SCENE, VIEWS, WRITABLE, invoke, render

CONTROLS = ("reference", "blank", "all-independent-materials", "shared-material-leak",
            "full-ring-rollback", "case-leaked-in-glb")


def run_control(run, config, index):
    name = config["control"]
    if name not in CONTROLS:
        raise ValueError("Unknown D12 control")
    if name == "blank":
        return
    work = run / "work"
    result = invoke(config["image"], work, "control.py", None, dict(index=index, name=name),
                    scene=SCENE if artifact(work, SCENE) else NO_SCENE, writable=WRITABLE)
    if result["status"]:
        raise RuntimeError(result["output"][-1800:])
    if index == 9:
        for subject, count in VIEWS.items():
            result = render(run, config, subject, list(range(count)), 1024)
            if result["status"]:
                raise RuntimeError(result["error"])
