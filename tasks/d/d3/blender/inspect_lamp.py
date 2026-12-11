"""Blender entry point. Each operation starts with auto-execution disabled."""

import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).parent))

import bpy

from assembly import choose_pose, examine, lamp, pack_pose
from interchange import compare
from visual import render


def dispatch(operation, args):
    if operation in {"scene", "export"}:
        report, poses = examine(args["poses"], exercise=args.get("exercise", False),
                                allow_studio=args.get("allow_studio", False))
        return compare(Path("/workspace/exports/lamp.glb"), poses) if operation == "export" else report
    if operation == "hierarchy":
        return {"objects": {obj.name: dict(type=obj.type, parent=obj.parent.name if obj.parent else None)
                            for obj in bpy.context.scene.objects},
                "actions": sorted(bpy.data.actions.keys())}
    if operation == "inspect":
        _, rig, parts = lamp()
        if args["action"] is not None and not choose_pose(rig, args["action"]):
            raise ValueError("Unknown Action in the saved scene")
        report, _ = pack_pose(rig, parts, public=True)
        for role in report["parts"].values():
            role.pop("signature", None)
        return report
    if operation == "render":
        return {"signature": render(args["action"], args["resolution"], args["views"], "/output")}
    raise ValueError("Unknown inspection operation")


def main():
    operation, raw = sys.argv[sys.argv.index("--")+1:]
    try:
        report = dispatch(operation, json.loads(raw))
        result = json.dumps(report, ensure_ascii=False, allow_nan=False)
    except (OSError, RuntimeError, KeyError, IndexError, TypeError, ValueError, ArithmeticError, struct.error) as exc:
        result = json.dumps({"error": f"{type(exc).__name__}: {str(exc)[:240]}"})
    Path("/output/report.json").write_text(result, encoding="utf-8")


if __name__ == "__main__":
    main()
