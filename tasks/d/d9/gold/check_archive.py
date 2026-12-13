"""Verify a checkout of the delivery without Blender or Docker."""

from pathlib import Path
from hashlib import sha256
import json
from PIL import Image
from tasks.d.d9 import canvas, sheet, bridge

root = Path(__file__).parent
files = json.loads((root / "exports/pipeline_manifest.json").read_text())["sha256"]
assert len(files) == 13
for key, h in files.items():
    assert sha256((root / key).read_bytes()).hexdigest() == h, key
rows = bridge.rows(root)
for w, key in [(3, canvas.V1), (5, canvas.FINAL)]:
    ops = [q for q in rows if q[0] <= w]
    board = canvas.replay(ops)
    assert board.project(ops) == json.loads((root / (key + ".canvas.json")).read_text())
    assert sheet.matches(board, root / (key + ".png"))
for folder in ["previews", "prints"]:
    for name in [
        "neutral-00",
        "neutral-01",
        "neutral-02",
        "neutral-03",
        "pose-00",
        "pose-01",
    ]:
        with Image.open(root / f"{folder}/{name}.png") as im:
            assert im.size == (1024, 1024)
            im.verify()
validation = root / "validation"
for w in (3, 5, 8):
    for key, signature in json.loads(
        (validation / f"signed-{w}.json").read_text()
    ).items():
        assert signature == "sha256:" + files[key], key
for key in files:
    if key.startswith("previews/"):
        receipt = json.loads(
            (validation / "renders" / Path(key).with_suffix(".json").name).read_text()
        )
        assert receipt["sha256"] == "sha256:" + files[key]
        assert receipt["scene_sha256"] == "sha256:" + files["scene/scene.blend"]
summary = json.loads((validation / "summary.json").read_text())
assert summary["replay"]["host"] == summary["replay"]["container"]
assert summary["score"] == 100 and all(
    x["memory_drop"] == 0 for x in summary["ablation"]
)
clearance = json.loads((validation / "clearance.json").read_text())
assert len(clearance) == 24 and all(
    len(frame) == 7 and not any(frame.values()) for frame in clearance.values()
)
print(
    "Verified 13 manifest entries, signed projects, board replay, renders and validation results."
)
