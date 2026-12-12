"""Resume a stopped D06 renderer between W07 view calls, keeping every original receipt."""

import argparse
import json
from pathlib import Path

from tasks.creation import desk, live, run
from .build import ROOT, digest, make_run, save, source


def resume(folder):
    with desk.lock(folder):
        m = desk.load(folder, "d1")
        desk.verify(folder, m)
        if (m["case"], m["turn"], m["sealed"], m["status"], m["runtime"]["harness"]) != (
            "d06",
            7,
            6,
            "running",
            "gold",
        ):
            raise ValueError("Expected the unsealed W07 of this build")
        records = [json.loads(x) for x in (folder / "trace/mcp.jsonl").read_text().splitlines()]
        assert [c["seq"] for c in records] == list(range(1, live.tool_count(folder) + 1))
        calls = [c for c in records if c["index"] == 7]
        assert calls[0]["args"]["code"] == source("studio", "studio()\nsave()")
        assert not any(c["result"].get("status") for c in calls)
        work = folder / "work"

        def tool(name, **args):
            result = live.dispatch(folder, m, name, args)
            if result.get("status") or result.get("error"):
                raise RuntimeError(str(result)[-700:])
            return result

        def seal(prompt, first):
            desk.seal(
                folder,
                m,
                dict(
                    builder="d06-gold",
                    order_digest=desk.digest(prompt.encode()),
                    first_tool=first,
                    last_tool=live.tool_count(folder),
                ),
            )

        frames = {}
        scene = digest(work / "scene/scene.blend")
        seq = 1
        for view in range(8):
            name = f"view-{view:02d}.png"
            for command, args in (
                ("render_multiview", dict(root=ROOT, resolution=256, view=view)),
                ("read_preview", dict(view=view)),
                ("render_multiview", dict(root=ROOT, resolution=1024, view=view)),
            ):
                if seq < len(calls):
                    entry = calls[seq]
                    assert entry["tool"] == command and entry["args"] == args
                    result = entry["result"]
                else:
                    # An output without a completed call is always rendered again.
                    print("Repeat", command, args, flush=True)
                    result = tool(command, **args)
                if command == "read_preview":
                    assert result["path"] == "previews/inspect-256/" + name
                seq += 1
            frames[name] = dict(
                png=digest(work / "previews" / name),
                preview=digest(work / "previews/inspect-256" / name),
                scene=scene,
            )
        assert seq >= len(calls) and scene == digest(work / "scene/scene.blend")
        save(folder / "d06-frames.json", frames)
        seal((folder / "trace/prompt-7.txt").read_text(), calls[0]["seq"])
        prompt = desk.release(folder, m)
        first = live.tool_count(folder) + 1
        for command in ("export_cat()", "reopen()"):
            tool("execute_bpy", code=source("handoff", command), open_existing=True)
        assert scene == digest(work / "scene/scene.blend")
        seal(prompt, first)
        print("Sealed W08", flush=True)
        report = run.finish(folder, m, "complete")
        desk.verify(folder, m)
        if not report["valid"]:
            raise ValueError("Check the desk audit")
        print("Official", report["total"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    base = parser.parse_args().base.resolve()
    resume(base / "d06-long")
    make_run(base / "d06-short", base / "d06-long")
