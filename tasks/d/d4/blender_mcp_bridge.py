"""Public D12 tools. The desk only receives measurements and its own files."""
import base64

from tasks.d.d1.blender_mcp_bridge import TOOLS as SHARED, spec, string
from tasks.d.d1.blender_runtime import artifact, execute

from .runtime import VIEWS, WRITABLE, probe, render, view_path

SELECT = {"subject": {"type": "string", "enum": list(VIEWS)},
          "view": {"type": "integer", "minimum": 0, "maximum": 3}}
TOOLS = [item for item in SHARED if item["name"] not in ("inspect_mesh_stats", "render_multiview")] + [
    spec("inspect_mesh_stats", "Report part bounds, topology, UVs and material names and values by figure.",
         {"root": string("Exact figure Empty name, e.g. FIG-01")}, ("root",)),
    spec("render_multiview", "Render the saved scene with Cycles. Choose family views 0–3 or chase 0–1. "
         "Choose one view per 1024 px call. Defaults to 256 px.",
         {**SELECT, "resolution": {"type": "integer", "enum": [256, 512, 1024]}}, ("subject",))]
READ = spec("read_preview", "Read one 256 px preview.", SELECT, ("subject", "view"))


def tools(config):
    return TOOLS + ([READ] if config.get("images") else [])


def call(run, config, name, args):
    image, work = config["image"], run / "work"
    if name == "execute_bpy":
        return execute(image, work, args["code"], args.get("open_existing", True),
                       writable=WRITABLE, prefix="d12-edit")
    if name in ("get_scene_hierarchy", "get_bounding_box", "ray_probe", "inspect_mesh_stats"):
        return probe(image, work, dict(tool=name, args=args), public=True)
    subject, view = args["subject"], args.get("view")
    resolution = args.get("resolution", 256)
    if (subject not in VIEWS or type(resolution) is not int or resolution not in (256, 512, 1024)
            or view is not None and (type(view) is not int or not 0 <= view < VIEWS[subject])):
        raise ValueError("Invalid subject, view or resolution")
    if name == "render_multiview":
        if resolution == 1024 and view is None:
            raise ValueError("Choose one view at 1024 px")
        return render(run, config, subject, [view] if view is not None else list(range(VIEWS[subject])), resolution)
    if name != "read_preview" or not config.get("images") or view is None:
        raise ValueError("Image feedback disabled or view missing")
    path = artifact(work, view_path(subject, view, 256))
    if not path or path.stat().st_size > 400_000 or not path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Render this view at 256 px before reading it")
    return dict(type="image", mimeType="image/png", data=base64.b64encode(path.read_bytes()).decode())
