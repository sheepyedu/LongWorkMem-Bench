"""Run from repo root. Each order is executed through the participant desk."""

import base64, sys
from pathlib import Path
from tasks.creation import desk, live
from tasks.d.d9 import bridge
from illustration import paint

home = Path(__file__).parent
r = Path(sys.argv[1]).resolve()
start = int(sys.argv[3]) if len(sys.argv) > 3 else None
if not r.exists():
    desk.initialize(
        r,
        "d9",
        dict(
            mode="isolated-turn" if start else "progressive",
            backend="b0",
            images=True,
            start=start or 1,
        ),
        dict(
            images_pinned=False,
            harness="artist",
            tool_specs=[],
            window_tools={
                f"W{i:02}": bridge.tools(dict(turn=i, images=True))
                for i in range(1, 11)
            },
        ),
        Path(sys.argv[4]).resolve() if start else None,
    )
m = desk.load(r)


def send(tool, **args):
    v = live.dispatch(r, m, tool, args)
    if v.get("status"):
        raise RuntimeError(str(v)[-1800:])
    if "data" in v:
        (
            r
            / f"d17-{w}-{args.get('region',tool)}-{args.get('subject','')}{args.get('view','')}.png"
        ).write_bytes(base64.b64decode(v["data"]))
    if "output" in v:
        print(v["output"][-600:])


for w in m["targets"]:
    if w <= m["sealed"] or w > int(sys.argv[2]):
        continue
    if m["turn"] < w:
        print(desk.release(r, m)[:50], flush=True)
    if w <= 5:
        already = [row for row in bridge.rows(r / "receipts") if row[0] == w]

        def pen(tool, **args):
            if already:
                assert already.pop(0) == [w, tool, args]
            else:
                send(tool, **args)

        paint(w, pen)
    else:
        if w == 6:
            send("read_own_concept", region="full")
        send(
            "execute_bpy",
            code=f"W={w}\n" + (home / "atelier.py").read_text(),
            open_existing=w > 6,
        )
        if w == 9:
            for subject, n in [("neutral", 4), ("pose", 2)]:
                for view in range(n):
                    for tool in ["render_multiview", "read_preview"]:
                        send(tool, subject=subject, view=view, resolution=1024)
    desk.seal(r, m)
    m = desk.load(r)
if m["sealed"] == m["targets"][-1]:
    from tasks.creation.run import finish

    print(finish(r, m, "complete"))
