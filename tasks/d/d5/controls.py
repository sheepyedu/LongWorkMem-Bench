"""Independent, hand-modelled reference and fault injections. No GT mount."""

from pathlib import Path
from tasks.d.d1.blender_runtime import execute
from .bridge import WRITABLE, call_tool

CONTROLS = (
    "reference",
    "blank",
    "silhouette-card-cheat",
    "generic-human-cylinder",
    "retopo-breaks-rig-and-keys",
    "missing-glb-shapekeys",
)


def control(run, config, index):
    name = config["control"]
    if name not in CONTROLS:
        raise ValueError("Unknown D13 control")
    if name == "blank":
        return
    if index == 1 or name not in CONTROLS[2:4] and index in (4, 5, 6, 7, 8):
        code = (
            f"step={index}\nfault={name!r}\n"
            + Path(__file__)
            .with_name("private")
            .joinpath("build_control.py")
            .read_text()
        )
        result = execute(
            config["image"], run / "work", code, writable=WRITABLE, prefix="d13"
        )
        if result["status"]:
            raise RuntimeError(result["output"][-1800:])
        if index == 7:
            for i in range(6):
                reply = call_tool(
                    run, config, "render_multiview", dict(view=i, resolution=1024)
                )
                if reply["status"]:
                    raise RuntimeError(reply)
