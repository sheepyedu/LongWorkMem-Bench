"""Deterministic input preparation from the single pinned drawing, no inferred views."""

from pathlib import Path
import hashlib
import os
from PIL import Image

SOURCE = Path(
    os.environ.get(
        "D13_REFERENCE",
        Path(__file__).resolve().parents[4] / "docs/design/d13-d16/D13.jpg",
    )
)
SHA = "efb7883eb4c7c2ce1ced4fb578059bd5330d9c6ba44bbea819a42216453f45c1"
# Native source coordinates. Exclude neighbouring outfits from the close-ups.
BOXES = {
    "front": (0, 48, 478, 1080),
    "side": (486, 48, 944, 1080),
    "back": (948, 48, 1415, 1080),
    "inner": (1425, 48, 1999, 1080),
    "face": (172, 53, 405, 304),
    "bow": (979, 333, 1129, 486),
}


def prepare(folder):
    if not SOURCE.is_file():
        raise FileNotFoundError(
            "Set D13_REFERENCE to an authorized local copy of the pinned D13 drawing"
        )
    if hashlib.sha256(SOURCE.read_bytes()).hexdigest() != SHA:
        raise ValueError("Unrecognized drawing")
    folder.mkdir(parents=True, exist_ok=True)
    with Image.open(SOURCE) as src:
        for view, box in BOXES.items():
            crop = src.crop(box)
            crop.thumbnail((1024, 1024))
            crop.save(folder / f"ref_{view}.png")
