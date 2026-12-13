"""Objective desk measurements and optional images. No catalogue of future assets."""

import base64

from tasks.creation import desk
from tasks.d.d1.blender_mcp_bridge import TOOLS as BASE, spec, string
from tasks.d.d1.blender_runtime import artifact, execute
from .references import CROPS
from .runtime import SCENE, VIEWS, WRITABLE, probe, render, view_path

SELECT = {
    "pose": string("Pose from the current brief or current for a draft"),
    "view": {"type": "integer", "minimum": 0, "maximum": 3},
    "resolution": {"type": "integer", "enum": [256, 512, 1024]},
}
TOOLS = [t for t in BASE if t["name"] in ("execute_bpy", "ray_probe", "get_bounding_box")] + [
    spec("get_scene_hierarchy", "List object parents, Actions and shape keys.", {}, ()),
    spec(
        "inspect_mesh_stats",
        "Measure bounds, volume, topology, UV area and finishes, optionally at frame one.",
        {"root": string("Root object"), "action": string("Existing Action")},
        ("root",),
    ),
    spec(
        "render_multiview",
        "Cycles views. Default 256 px. Choose one view at a time at 1024 px.",
        SELECT,
        ("pose",),
    ),
]
IMAGES = [
    spec(
        "read_reference",
        "Read a sheet region. detail shows the soles. Kiki by Tyson Tan, CC BY-SA 4.0.",
        {"region": {"type": "string", "enum": ["full", *CROPS]}},
        ("region",),
    ),
    spec("read_preview", "Read a rendered PNG. Default 256 px.", SELECT, ("pose", "view")),
]


def tools(config):
    return TOOLS + (IMAGES if config.get("images") else [])


def read_image(run, rel):
    from PIL import Image

    work = run / "work"
    path = artifact(work, rel)
    if not path or path.stat().st_size > 16_000_000:
        raise ValueError(
            "PNG unavailable. Check the requested region or render the same pose, view and resolution first."
        )
    try:
        with Image.open(path) as image:
            if image.format != "PNG" or image.width * image.height > 24000000:
                raise ValueError("Invalid PNG")
            image.verify()
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("Invalid PNG") from exc
    scene = artifact(work, SCENE)
    folder = run / "receipts/images"
    folder.mkdir(parents=True, exist_ok=True)
    desk.write(
        folder / f"{len(list(folder.iterdir())):05d}.json",
        dict(
            path=rel, sha256=desk.file_digest(path), scene_sha256=desk.file_digest(scene) if scene else None
        ),
    )
    return dict(type="image", mimeType="image/png", data=base64.b64encode(path.read_bytes()).decode())


def call(run, config, name, args):
    image, work = config["image"], run / "work"
    if name not in {s["name"] for s in tools(config)}:
        raise ValueError("Tool unavailable")
    if not isinstance(args, dict):
        raise ValueError("Expected an argument object")
    if name == "execute_bpy":
        if not isinstance(args.get("code"), str) or type(args.get("open_existing", True)) is not bool:
            raise ValueError("Expected Blender Python code and an optional boolean open_existing")
        return execute(
            image, work, args["code"], args.get("open_existing", True), writable=WRITABLE, prefix="d14-edit"
        )
    if name == "read_reference":
        region = args.get("region")
        if region not in ("full", *CROPS):
            raise ValueError("Invalid region")
        return read_image(run, f"input/references/{region}.png")
    if name not in ("render_multiview", "read_preview"):
        return probe(image, work, dict(tool=name, args=args), public=True)
    subject = args["pose"].lower().removeprefix("pose_") if isinstance(args.get("pose"), str) else ""
    view, resolution = args.get("view"), args.get("resolution", 256)
    count = VIEWS.get(subject, 4 if subject == "current" and resolution != 1024 else 0)
    if (
        not count
        or type(resolution) is not int
        or resolution not in (256, 512, 1024)
        or view is not None
        and (type(view) is not int or not 0 <= view < count)
    ):
        raise ValueError("Invalid pose, view or resolution")
    if name == "render_multiview":
        if resolution == 1024 and view is None:
            raise ValueError("Choose one view at 1024 px")
        return render(run, config, subject, [view] if view is not None else list(range(count)), resolution)
    if view is None:
        raise ValueError("Missing view")
    return read_image(run, view_path(subject, view, resolution))
