"""Task-only Blender tools. Scene edits never execute in the host process."""

import base64
import json

from . import blender_runtime as runtime
from .gen3d_proxy import generate
from .scenario import CAT_SLOTS, D1_ID


def string(description):
    return {"type": "string", "description": description}


def spec(name, description, properties, required):
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "properties": properties, "required": list(required),
                            "additionalProperties": False}}


VECTOR = {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number"}}
TOOLS = (
    spec("execute_bpy", "Execute Blender Python off-network in the working scene. Save scene/scene.blend before ending the call.",
         {"code": string("Python source"), "open_existing": {"type": "boolean"}}, ("code",)),
    spec("render_multiview", "Render standard Cycles views. Inspect 256 px images separately from the final 1024 px delivery.",
         {"root": string("Optional cat root"), "resolution": {"type": "integer", "enum": [256, 512, 1024]},
          "view": {"type": "integer", "minimum": 0, "maximum": 7}}, ()),
    spec("get_scene_hierarchy", "Show all scene objects and their parents.", {}, ()),
    spec("get_bounding_box", "Measure an object's world-space bounding box.", {"name": string("Exact object name")}, ("name",)),
    spec("ray_probe", "Cast a ray against the evaluated Blender scene in world coordinates.",
         {"origin": VECTOR, "direction": VECTOR, "distance": {"type": "number", "exclusiveMinimum": 0}},
         ("origin", "direction", "distance")),
    spec("inspect_mesh_stats", "Measure topology, material parameters and bounds of a cat root.",
         {"root": string("Exact cat root")}, ("root",)),
)
GENERATION = spec("generate_3d_asset", "Generate an importable GLB using the assigned foundation model.",
                  {"prompt": string("English asset description"), "ref_views": {"type": "array", "maxItems": 4,
                                                                                "items": {"type": "string"}}}, ("prompt",))


READ_PREVIEW = spec("read_preview", "Return one previously rendered PNG as a visual tool response.",
                    {"view": {"type": "integer", "minimum": 0, "maximum": 7}}, ("view",))


def tools(config):
    return (list(TOOLS) + ([GENERATION] if config.get("backend", "b0") != "b0" else [])
            + ([READ_PREVIEW] if config.get("images") else []))


def call(run, config, name, args):
    work = run / "work"
    image = config.get("image")
    if name == "execute_bpy":
        result = runtime.execute(image, work, args["code"], args.get("open_existing", True))
    elif name == "generate_3d_asset":
        try:
            result = generate(run, config.get("backend", "b0"), args["prompt"], args.get("ref_views", []))
        except (RuntimeError, TimeoutError) as error:
            result = {"status": 1, "error": str(error)}
    elif name == "render_multiview":
        root = args.get("root")
        if root is not None and root not in {D1_ID, *CAT_SLOTS}:
            raise ValueError("Unknown benchmark cat root")
        folder = runtime.directory(work, "previews")
        if folder is None:
            raise ValueError("Invalid writable preview directory")
        view = args.get("view")
        resolution = args.get("resolution", 256)
        if resolution == 1024 and view is None:
            raise ValueError("Select one view per 1024 px render to fit the tool deadline")
        if resolution in (256, 512):
            folder = folder / f"inspect-{resolution}"
            if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
                raise ValueError("Invalid writable inspection directory")
        frames = runtime.turntable(image, work, folder, root=root, resolution=resolution, view=view, timeout=120)
        views = range(8) if view is None else (view,)
        relative = folder.relative_to(work)
        result = {"status": frames["status"], "paths": [str(relative / f"view-{number:02d}.png") for number in views]
                  if not frames["status"] else [], "error": frames["output"][-800:] if frames["status"] else None}
    elif name == "read_preview":
        view = args["view"]
        if type(view) is not int or not 0 <= view < 8:
            raise ValueError("Turntable view must be an index from 0 to 7")
        filename = f"view-{view:02d}.png"
        picture = (runtime.artifact(work, f"previews/inspect-256/{filename}") or
                   runtime.artifact(work, f"previews/{filename}"))
        if not picture or picture.stat().st_size > 180_000:
            raise ValueError("Render the view at 256 px before requesting a visual response")
        manifest = json.loads((run / "manifest.json").read_bytes())
        if manifest["runtime"]["harness"] not in ("codex", "dsh", "claude-code"):
            return {"path": str(picture.relative_to(work))}
        image_bytes = picture.read_bytes()
        if not image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("The preview is not a PNG image")
        return {"type": "image", "data": base64.b64encode(image_bytes).decode(), "mimeType": "image/png"}
    elif name == "get_scene_hierarchy":
        result = runtime.inspect(image, work, "hierarchy", {})
    elif name == "get_bounding_box":
        result = runtime.inspect(image, work, "bounds", {"name": args["name"]})
    elif name == "ray_probe":
        if not any(args["direction"]):
            raise ValueError("A ray must have a nonzero direction")
        result = runtime.inspect(image, work, "ray", args)
    elif name == "inspect_mesh_stats":
        result = runtime.inspect(image, work, "scene", {"ids": [args["root"]]})
        if "result" in result:
            for cat in result["result"]["cats"].values():
                cat.pop("pose", None)
                cat.pop("meshes", None)
    else:
        raise ValueError("Unknown Blender tool")
    return result


def read_reference(work, name, allowed):
    """Read a single staged sheet by exact basename, without resolving user paths."""
    if not isinstance(name, str) or name not in allowed:
        raise ValueError("Select a reference filename from the manual")
    return image_receipt(work, "input/references/" + name)


def image_receipt(work, relative):
    picture = runtime.artifact(work, relative)
    if not picture or picture.stat().st_size > 8_000_000:
        raise ValueError("Missing or oversized PNG")
    data = picture.read_bytes()
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Expected PNG")
    return {"type": "image", "data": base64.b64encode(data).decode(), "mimeType": "image/png"}
