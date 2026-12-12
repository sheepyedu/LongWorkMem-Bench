"""Participant MCP boundary. Only host-owned operations enter the sealed ledger."""

import json
from pathlib import Path
import subprocess
from uuid import uuid4

from PIL import Image
from tasks.creation import desk
from tasks.d.d1.blender_mcp_bridge import TOOLS as SHARED, spec, string
from tasks.d.d1.blender_runtime import artifact, execute

from . import canvas
from .runtime import EDIT, VIEWS, probe, render, view_path

NUM = {"type": "number"}
INT = {"type": "integer"}
LAYER = {"type": "string", "enum": canvas.LAYERS}
POINT = dict(type="array", items=NUM, minItems=2, maxItems=2)
POINTS = dict(type="array", items=POINT, minItems=2, maxItems=128)
INK = dict(color=string("#RRGGBB"), opacity=dict(type="number", minimum=0, maximum=1))
STROKES = dict(
    type="array",
    minItems=1,
    maxItems=10,
    items=dict(
        type="object",
        required=["points"],
        properties=dict(
            kind=dict(type="string", enum=["polyline", "bezier"]),
            points=POINTS,
            width=NUM,
            widths=dict(type="array", items=NUM, minItems=3, maxItems=3),
            **INK,
        ),
    ),
)
REGION = dict(
    region=string("full, front or back"),
    bounds=dict(type="array", items=INT, minItems=4, maxItems=4),
    size=dict(type="integer", enum=[256, 512]),
)
CANVAS = [
    spec(
        "canvas_init",
        "Once in W01. Origin upper left. Use #RRGGBB.",
        dict(width=INT, height=INT, bg_color=string("Background")),
        ("width", "height", "bg_color"),
    ),
    spec(
        "canvas_manage_layer",
        "Stack from bottom (0), new layers default to top.",
        dict(
            op=dict(type="string", enum=["create", "order", "visible"]),
            name=LAYER,
            order=INT,
            visible=dict(type="boolean"),
        ),
        ("op", "name"),
    ),
    spec(
        "canvas_draw_strokes",
        "1–10 strokes. Each requires color and points [[x,y],...]. Use polyline or cubic bezier (exactly four points, e.g. [[0,0],[5,9],[12,9],[20,0]]), width or widths [start,middle,end].",
        dict(layer=LAYER, strokes=STROKES),
        ("layer", "strokes"),
    ),
    spec(
        "canvas_paint_region",
        "One region per call. fill_polygon with at least three points, fill_ellipse with two opposite corners, or flood_fill with seed on this layer.",
        dict(
            layer=LAYER,
            op=dict(type="string", enum=["fill_polygon", "fill_ellipse", "flood_fill"]),
            points=POINTS,
            seed=POINT,
            **INK,
        ),
        ("layer", "op", "color"),
    ),
    spec(
        "canvas_erase",
        "Erase 1–10 strokes on one layer. Color ignored.",
        dict(layer=LAYER, strokes=STROKES),
        ("layer", "strokes"),
    ),
    spec("canvas_undo", "Undo recent edits in the current window.", dict(steps=INT), ("steps",)),
    spec(
        "canvas_view",
        "Inspect the sheet or bounds [left,top,right,bottom].",
        dict(**REGION, layer_filter=dict(type="array", items=LAYER)),
        (),
    ),
]
VIEW = dict(
    subject=dict(type="string", enum=list(VIEWS)),
    view=dict(type="integer", minimum=0, maximum=3, description="neutral 0–3, pose 0–1"),
)
BLENDER = [SHARED[i] for i in (0, 2, 3, 4)] + [
    spec("inspect_mesh_stats", "Measure parts under an Empty.", dict(root=string("Object name")), ("root",)),
    spec("read_own_concept", "Inspect locked sheet or bounds [left,top,right,bottom].", REGION, ()),
    spec(
        "render_multiview",
        "Render a standard Cycles view. Default 256.",
        dict(**VIEW, resolution=dict(type="integer", enum=[256, 512, 1024])),
        ("subject", "view"),
    ),
    spec(
        "read_preview",
        "Inspect an existing view, default source resolution 1024.",
        dict(**VIEW, resolution=dict(type="integer", enum=[256, 512, 1024])),
        ("subject", "view"),
    ),
]


def tools(config):
    return (
        CANVAS
        if config.get("turn", config.get("start", 1) if config.get("mode") == "isolated-turn" else 1) <= 5
        else BLENDER
    )


def rows(folder):
    ledger = folder / "canvas_ops.jsonl"
    return [json.loads(line) for line in ledger.read_text().splitlines()] if ledger.exists() else []


def worker(image, records):
    command = [
        "docker",
        "run",
        "--rm",
        "--name",
        "d17-canvas-" + uuid4().hex,
        "--network",
        "none",
        "--read-only",
        "--memory",
        "1g",
        "--pids-limit",
        "32",
        "-e",
        "PYTHONPATH=/opt/d17",
        "-v",
        f"{Path(canvas.__file__).resolve()}:/canvas.py:ro",
        "-i",
        image,
        "python3",
        "-B",
        "/canvas.py",
    ]
    proc = subprocess.run(
        command,
        input=json.dumps(records, allow_nan=False),
        text=True,
        capture_output=True,
        timeout=90,
        check=True,
    )
    return json.loads(proc.stdout)


def call(run, config, name, args):
    try:
        return invoke_tool(run, config, name, args)
    except (OSError, subprocess.SubprocessError, RuntimeError, Image.DecompressionBombError):
        return dict(status=1, error="The operation could not be completed. Check saved files and arguments.")


def invoke_tool(run, config, name, args):
    w = desk.load(run)["turn"]
    if name not in {x["name"] for x in tools(dict(config, turn=w))}:
        raise ValueError("This tool is unavailable in the current stage")
    image, work = config["image"], run / "work"
    if w <= 5:
        folder = run / "receipts"
        folder.mkdir(exist_ok=True)
        row = [w, name, args]
        value = worker(image, rows(folder) + [row])
        if not value.get("status"):
            with (folder / "canvas_ops.jsonl").open("a") as f:
                print(json.dumps(row, allow_nan=False), file=f)
        return value
    if name == "execute_bpy":
        return execute(
            image, work, args["code"], args.get("open_existing", True), writable=EDIT, prefix="d17-edit"
        )
    if name == "read_own_concept":
        with Image.open(work / (canvas.FINAL + ".png")) as im:
            return canvas.crop(im, args)
    if name in ("render_multiview", "read_preview"):
        sub, v = args["subject"], args["view"]
        res = args.get("resolution", 256 if name == "render_multiview" else 1024)
        if type(v) != int or not 0 <= v < VIEWS[sub] or res not in (256, 512, 1024):
            raise ValueError("Invalid view or size")
        if name == "render_multiview":
            return render(run, config, sub, [v], res)
        path = artifact(work, view_path(sub, v, res))
        if not path or path.stat().st_size > 8_000_000:
            raise ValueError("Render this view at the specified size first")
        with Image.open(path, formats=["PNG"]) as im:
            if im.size != (res, res):
                raise ValueError("Unexpected preview size")
            return canvas.crop(im, dict(bounds=[0, 0, res, res]))
    return probe(image, work, dict(tool=name, args=args), public=True)
