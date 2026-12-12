from pathlib import Path
from shutil import copyfile
from tasks.c1.runstate import mounted_temporary_directory
from tasks.creation import desk
from tasks.d.d1 import blender_mcp_bridge as shared
from tasks.d.d1.blender_runtime import _run, artifact, execute
from .tickets import REFS, VIEWS

WRITABLE = ("scene", "exports", "previews", "notes", "history", "scratch")
VIEW = {"type": "integer", "minimum": 0, "maximum": 5}
SCRIPT = Path(__file__).with_name("blender") / "preview.py"


def tools(config):
    return (
        [
            shared.TOOLS[0],
            shared.spec(
                "read_reference",
                "Return a supplied reference crop as PNG. In a JS wrapper display the returned data URL string directly with image(await tools.read_reference({name})).",
                {"name": {"type": "string", "enum": list(REFS)}},
                ("name",),
            ),
            shared.spec(
                "render_multiview",
                "Render one Cycles view, 0 front, 1 back, 2 left, 3 right, 4 and 5 showcase. Default 256. Use 1024 for delivery and keep the resulting PNG unchanged.",
                {
                    "view": VIEW,
                    "resolution": {"type": "integer", "enum": [256, 512, 1024]},
                },
                ("view",),
            ),
            shared.spec(
                "read_preview",
                "Return a rendered PNG. Specify the same resolution (default 256). In a JS wrapper use image(await tools.read_preview({view,resolution})).",
                {
                    "view": VIEW,
                    "resolution": {"type": "integer", "enum": [256, 512, 1024]},
                },
                ("view",),
            ),
        ]
        if config.get("images")
        else []
    )


def call_tool(run, config, name, args):
    work = run / "work"
    if not config.get("images"):
        raise ValueError("D13 requires --images")
    if name == "read_reference":
        return shared.read_reference(work, args["name"], REFS)
    if name == "execute_bpy":
        return execute(
            config["image"],
            work,
            args["code"],
            args.get("open_existing", True),
            writable=WRITABLE,
            prefix="d13",
        )
    i = args["view"]
    res = args.get("resolution", 256)
    if (
        type(i) is not int
        or not 0 <= i < 6
        or type(res) is not int
        or res not in (256, 512, 1024)
    ):
        raise ValueError("Invalid view or resolution")
    rel = "previews/" + ("" if res == 1024 else f"inspect-{res}-") + VIEWS[i] + ".png"
    if name == "read_preview":
        return shared.image_receipt(work, rel)
    if name != "render_multiview":
        raise ValueError("Unknown tool")
    if i >= 4 and desk.read(run / "manifest.json")["turn"] < 5:
        return {
            "status": 1,
            "error": "Showcase views are not available yet. Use views 0 to 3.",
        }
    with mounted_temporary_directory(prefix="d13-view-") as out:
        with mounted_temporary_directory(prefix="d13-camera-") as scripts:
            for filename in ("preview.py", "views.py"):
                copyfile(SCRIPT.parent / filename, scripts / filename)
            reply = _run(
                config["image"],
                work,
                scripts / SCRIPT.name,
                args=(str(i), str(res)),
                output=out,
                prefix="d13",
            )
        if reply["status"]:
            return dict(
                status=1,
                error="Render failed. Check the saved scene, camera, pose and lighting.",
            )
        target = work / rel
        if (
            target.is_symlink()
            or target.parent.is_symlink()
            or target.exists()
            and not artifact(work, rel)
        ):
            raise ValueError("Invalid target")
        copyfile(out / "render.png", target)
        if res == 1024:
            desk.write(
                run / "receipts" / (VIEWS[i] + ".json"),
                dict(
                    sha256=desk.file_digest(target),
                    scene=desk.file_digest(work / "scene/scene.blend"),
                ),
            )
        return dict(status=0, path=rel, sha256=desk.file_digest(target))
