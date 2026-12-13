"""Public Blender operations. Reference names describe the source, never future objects."""

import base64
from tasks.creation import desk
from tasks.d.d1.blender_mcp_bridge import TOOLS as BASE, spec, string
from tasks.d.d1.blender_runtime import artifact, execute

from .runtime import VIEWS, WRITABLE, probe, render, render_receipt, view_path

REGIONS = {
    "full": None,
    "front": (75, 65, 895, 1925),
    "side": (894, 65, 1581, 1904),
    "back": (1584, 60, 2400, 1920),
    "detail": (2430, 290, 3240, 1490),
    "headband": (2435, 482, 3045, 826),
    "bow": (2610, 880, 2960, 1145),
    "wings": (2525, 1262, 3020, 1480),
    "symbol": (2906, 288, 3240, 640),
}
SELECT = {
    "pose": string("neutral (default) or a requested display Action"),
    "view": {"type": "integer", "minimum": 0, "maximum": 3},
    "resolution": {"type": "integer", "enum": [256, 512, 1024]},
}
TOOLS = [BASE[i] for i in (0, 2, 3, 4)] + [
    spec(
        "inspect_mesh_stats",
        "Read bounds, volume, faces, normals, UV and materials. Optional Action at frame 1.",
        {"root": string("Root object"), "action": string("An existing Action")},
        ("root",),
    ),
    spec(
        "render_multiview",
        "One Cycles view. Default 256. Neutral 0 front, 1 back, 2 left, 3 right. Display 0 front, 1 three-quarter.",
        SELECT,
        ("view",),
    ),
]
IMAGES = [
    spec(
        "read_reference",
        'Read an original PNG crop. With a JS wrapper display via image(await tools.read_reference({region:"front"})).',
        {"region": {"type": "string", "enum": list(REGIONS)}},
        ("region",),
    ),
    spec(
        "read_preview",
        "Read the matching rendered PNG (default 256). With a JS wrapper use image(await tools.read_preview({view:0})).",
        SELECT,
        ("view",),
    ),
]


def tools(config):
    return TOOLS + (IMAGES if config.get("images") else [])


def picture(work, rel, sha=None):
    path = artifact(work, rel)
    if (
        not path
        or path.stat().st_size > 16_000_000
        or sha
        and desk.file_digest(path) != sha
    ):
        raise ValueError("Missing or changed PNG. Check selection and render settings.")
    raw = path.read_bytes()
    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Expected a PNG file")
    return dict(type="image", mimeType="image/png", data=base64.b64encode(raw).decode())


def call_tool(run, config, name, args):
    image, work = config["image"], run / "work"
    if name not in {t["name"] for t in tools(config)}:
        raise ValueError("Unknown tool")
    if name == "read_reference":
        region = args["region"]
        if region not in REGIONS:
            raise ValueError("Invalid region")
        return picture(
            work,
            f"input/references/{region}.png",
            desk.read(run / "receipts/references.json")[region],
        )
    if name == "execute_bpy":
        return execute(
            image,
            work,
            args["code"],
            args.get("open_existing", True),
            writable=WRITABLE,
            prefix="d16-edit",
        )
    if name not in ("render_multiview", "read_preview"):
        return probe(image, work, dict(tool=name, args=args), public=True)
    pose, view, res = (
        args.get("pose", "neutral"),
        args["view"],
        args.get("resolution", 256),
    )
    if (
        type(view) is not int
        or type(res) is not int
        or res not in (256, 512, 1024)
        or (pose != "neutral" and desk.read(run / "manifest.json")["turn"] < 5)
        or pose not in VIEWS
        or not 0 <= view < VIEWS[pose]
    ):
        raise ValueError("Unavailable pose, view or resolution")
    if name == "render_multiview":
        return render(run, config, pose, [view], res)
    rel = view_path(pose, view, res)
    receipt = artifact(run / "receipts", render_receipt(pose, view, res))
    if not receipt:
        raise ValueError("Render the requested preview first.")
    return picture(work, rel, desk.read(receipt)["sha256"])
