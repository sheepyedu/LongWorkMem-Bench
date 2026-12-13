"""Derive an artist-facing inventory from official measurements without touching the scene."""

import json, math, sys
from pathlib import Path
from tasks.d.d9 import checks, bridge, canvas

run = Path(sys.argv[1])
e = json.loads((run / "review/d17/evidence.json").read_text())
data = e["scenes"]["10"]
board = canvas.replay(bridge.rows(run / "receipts"))
h, w = checks.span(data["parts"])
front = e["measures"]["5"]
palette = {}
for role, swatch in front["palette"].items():
    part = data["parts"][checks.PREFIX + ("basket" if role == "cloth" else role)]
    mats = part["mats"]

    def delta(m):
        return math.dist(checks.srgb(m), [x / 255 for x in swatch])

    m = (
        min(mats, key=delta)
        if role in ("basket", "cloth")
        else max(mats, key=lambda m: m["area"])
    )
    palette[role] = dict(srgb8=swatch, material=m["name"], distance=round(delta(m), 7))
spec = dict(
    title="Rowan Courier",
    blender="4.2.5",
    canvas=dict(
        strokes=board.strokes, fills=board.fills, views=board.views, protected=e["keep"]
    ),
    palette=palette,
    dimensions=dict(
        height_m=h,
        width_m=w,
        sheet_ratio=front["aspect"],
        relative_error=abs(h / w / front["aspect"] - 1),
    ),
    faces=sum(p["faces"] for p in data["parts"].values()),
    parts={
        k: dict(
            faces=p["faces"], closed=checks.closed(p), uv=p["uv"], weights=p["weights"]
        )
        for k, p in data["parts"].items()
    },
    bones=data["bones"],
    keys=data["keys"],
    action=data["active"],
    glb_actions=e["loaded"]["actions"],
    glb_mesh_count=len(e["loaded"]["parts"]),
    glb_keys=e["loaded"]["keys"],
)
print(json.dumps(spec, ensure_ascii=False, indent=2))
