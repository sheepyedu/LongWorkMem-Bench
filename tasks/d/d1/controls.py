"""Build native Blender control artifacts through the participant image."""

from . import blender_runtime as runtime
from .scenario import BREEDS, CAT_SLOTS, CONTROLS, D1_ID, case_for, target
from .tickets import D1_PROFILES


def manifest_cat(identifier, case, position, filename):
    breed = BREEDS[case.breed]
    return {"id": identifier, "breed": case.breed, "style": case.style, "pose": case.pose, "position": position,
            "height": (breed.shoulder[0] + breed.shoulder[1]) / 2, "label": breed.label, "glb": filename}


def run_control(run, config, index, *, multi=False):
    fault = config["control"].replace("_", "-")
    if fault not in CONTROLS:
        raise ValueError("Unknown Blender control")
    if fault == "blank":
        return
    work = run / "work"
    image = config.get("image")
    if multi:
        present = min(index, 6) + (index >= 9)
        cats = [manifest_cat(identifier, case, position, identifier + ".glb")
                for identifier, (case, position) in list(CAT_SLOTS.items())[:present]]
    else:
        case = case_for(config)
        stages = D1_PROFILES[case.depth][index - 1]
        cats = [manifest_cat(D1_ID, case, (0, 0), "cat.glb")]
    runtime.control(image, work, {"index": index, "fault": fault, "cats": cats, "multi": multi,
                                   "target": target(config["variant"]), "export": index == 10 if multi else 8 in stages})
    if not multi and 7 in stages and fault != "flat-card-shortcut":
        result = runtime.turntable(image, work, work / "previews", root=D1_ID)
        if result["status"]:
            raise RuntimeError(f"Blender control rendering failed: {result['output'][-2000:]}")
