"""Dispatch the public Blender editing and objective measurement tools."""

import base64

from tasks.d.d1 import blender_mcp_bridge as shared
from tasks.d.d1.blender_runtime import artifact, execute

from .runtime import POSES, ROOT, VIEW_COUNT, WRITABLE, probe, render, view_path

ACTIONS = {"type": "string", "enum": list(POSES)}
TOOLS = [
    next(item for item in shared.TOOLS if item["name"] == "execute_bpy"),
    shared.spec("get_scene_hierarchy", "Read the saved scene hierarchy and Action names.", {}, ()),
    *(item for item in shared.TOOLS if item["name"] in ("get_bounding_box", "ray_probe")),
    shared.spec("inspect_mesh_stats", "Measure a saved lamp in its current state or at frame 1 of an Action. "
                "Reports objective part bounds, mesh volumes, centroids and axes. The optional root is lamp__root.",
                {"root": {"type": "string", "enum": [ROOT]}, "action": ACTIONS}, ()),
    shared.spec("render_multiview", "Render standard lamp views from the saved Action. WORK accepts views 0–3. "
                "STORAGE accepts views 0–1. Select one view per 1024px delivery call. "
                "Use 256px views for image tool receipts.",
                {"root": {"type": "string", "enum": [ROOT]}, "action": {"type": "string", "enum": list(VIEW_COUNT)},
                 "resolution": {"type": "integer", "enum": [256, 512, 1024]},
                 "view": {"type": "integer", "minimum": 0, "maximum": 3}}, ("action",)),
]
READ = shared.spec("read_preview", "Return a rendered 256px lamp image.", {
    "action": {"type": "string", "enum": list(VIEW_COUNT)},
    "view": {"type": "integer", "minimum": 0, "maximum": 3},
}, ("action", "view"))


def tools(config):
    return [*TOOLS, *([READ] if config.get("images") else [])]


def call(run, config, name, args):
    if name == "execute_bpy":
        return execute(config["image"], run / "work", args["code"], args.get("open_existing", True),
                       writable=WRITABLE)
    if name == "get_scene_hierarchy":
        return probe(config["image"], run / "work", "hierarchy")
    if name == "inspect_mesh_stats":
        action = args.get("action")
        if args.get("root", ROOT) != ROOT or (action is not None and action not in POSES):
            raise ValueError("Unknown lamp root or Action")
        return probe(config["image"], run / "work", "inspect", {"action": action})
    if name in ("render_multiview", "read_preview"):
        action = args["action"]
        resolution = args.get("resolution", 256)
        view = args.get("view")
        if (action not in VIEW_COUNT or resolution not in (256, 512, 1024) or
                (view is not None and (type(view) is not int or not 0 <= view < VIEW_COUNT[action]))):
            raise ValueError("Invalid Action, view or resolution")
        if name == "render_multiview":
            if resolution == 1024 and view is None:
                raise ValueError("Select one view per 1024px call")
            return render(run, config, action, resolution, [view] if view is not None
                          else list(range(VIEW_COUNT[action])))
        if not config.get("images") or view is None:
            raise ValueError("Image feedback is disabled or the view is missing")
        path = artifact(run / "work", view_path(action, view, 256))
        if not path or path.stat().st_size > 400_000:
            raise ValueError("Render this Action and view at 256px before reading it")
        data = path.read_bytes()
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Invalid PNG")
        return {"type": "image", "data": base64.b64encode(data).decode(), "mimeType": "image/png"}
    return shared.call(run, config, name, args)
