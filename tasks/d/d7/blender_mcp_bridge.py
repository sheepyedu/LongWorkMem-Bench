"""The editor mounts only one public script at a time."""

import base64
from tasks.d.d1.blender_mcp_bridge import TOOLS as SHARED, spec, string
from tasks.d.d1.blender_runtime import artifact, execute
from tasks.creation import desk
from .reference import CROPS
from .runtime import VIEWS, WRITABLE, probe, render, view_path

SELECT = dict(
    pose=string("neutral or a commissioned rig Action"),
    view={"type": "integer", "minimum": 0, "maximum": 3},
    resolution={"type": "integer", "enum": [256, 512, 1024]},
)
TOOLS = [
    s
    for s in SHARED
    if s["name"]
    not in ("inspect_mesh_stats", "render_multiview", "get_scene_hierarchy")
] + [
    spec(
        "get_scene_hierarchy", "Show parents, objects, Actions and shape keys.", {}, ()
    ),
    spec(
        "inspect_mesh_stats",
        "Measure bounds, volume, topology, UVs and assigned Principled finishes. Optional Action at frame 1.",
        dict(root=string("Character root"), action=string("Exact rig Action")),
        (),
    ),
    spec(
        "render_multiview",
        "Render one Cycles PNG, neutral 0 front, 1 back, 2 side, 3 rear detail. Default 256 px.",
        SELECT,
        ("pose", "view"),
    ),
]
IMAGES = [
    spec(
        "read_preview",
        "Show one saved PNG. Match the pose, view and resolution used to render. In JS use image(await tools.read_preview(args)).",
        SELECT,
        ("pose", "view"),
    ),
    spec(
        "read_reference",
        "Show a supplied PNG region. In JS use image(await tools.read_reference({region:'front'})).",
        {"region": {"type": "string", "enum": list(CROPS)}},
        ("region",),
    ),
]


def tools(config):
    return TOOLS + (IMAGES if config.get("images") else [])


def picture(run, relative):
    path = artifact(run / "work", relative)
    if not path or path.stat().st_size > 8000000:
        raise ValueError("PNG absent or too large")
    data = path.read_bytes()
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Expected PNG")
    folder = run / "receipts/reads"
    folder.mkdir(parents=True, exist_ok=True)
    scene = artifact(run / "work", "scene/scene.blend")
    desk.write(
        folder
        / (f"{len(list(folder.iterdir())):06d}-" + desk.digest(data)[7:] + ".json"),
        dict(
            path=relative,
            sha256=desk.digest(data),
            scene_sha256=desk.file_digest(scene) if scene else None,
        ),
    )
    return dict(
        type="image", mimeType="image/png", data=base64.b64encode(data).decode()
    )


def call(run, config, name, args):
    if name not in {s["name"] for s in tools(config)}:
        raise ValueError("Unavailable tool")
    image, work = config["image"], run / "work"
    if name == "read_reference":
        region = args.get("region")
        if not isinstance(region, str) or region not in CROPS:
            raise ValueError("Select a supplied region")
        return picture(run, "input/references/" + region + ".png")
    if name == "execute_bpy":
        return execute(
            image,
            work,
            args["code"],
            args.get("open_existing", True),
            writable=WRITABLE,
            prefix="d15-edit",
        )
    if name in (
        "get_scene_hierarchy",
        "get_bounding_box",
        "ray_probe",
        "inspect_mesh_stats",
    ):
        return probe(image, work, dict(tool=name, args=args), public=True)
    pose, view, res = args.get("pose"), args.get("view"), args.get("resolution", 256)
    if (
        not isinstance(pose, str)
        or pose not in VIEWS
        or type(view) is not int
        or not 0 <= view < VIEWS[pose]
        or type(res) is not int
        or res not in (256, 512, 1024)
        or pose != "neutral"
        and desk.read(run / "manifest.json")["turn"] < 5
    ):
        raise ValueError("Invalid or unavailable pose, view or resolution")
    if name == "render_multiview":
        return render(run, config, pose, [view], res)
    return picture(run, view_path(pose, view, res))
