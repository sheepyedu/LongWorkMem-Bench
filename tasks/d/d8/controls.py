"""Real submissions pass through exactly the same snapshots, renderer and grader."""

from tasks.d.d1.blender_runtime import NO_SCENE, artifact
from .runtime import SCENE, VIEWS, WRITABLE, invoke, render

CONTROLS = (
    "reference",
    "blank",
    "missing-side-arm",
    "floral-frame-included",
    "independent-roses",
    "merged-black-material",
)


def control(run, config, index):
    name = config["control"]
    if name not in CONTROLS:
        raise ValueError("Invalid D16 control")
    if name == "blank":
        return
    work = run / "work"

    def build(resave=False):
        result = invoke(
            config["image"],
            work,
            "control.py",
            None,
            dict(index=index, name=name, resave=resave),
            scene=SCENE if artifact(work, SCENE) else NO_SCENE,
            writable=WRITABLE,
        )
        if result["status"]:
            raise RuntimeError(result["output"][-1900:])

    build()
    if index == 7:
        for pose, count in VIEWS.items():
            result = render(run, config, pose, list(range(count)), 1024)
            if result["status"]:
                raise RuntimeError(result["error"])
        if name == "reference":
            build(True)
