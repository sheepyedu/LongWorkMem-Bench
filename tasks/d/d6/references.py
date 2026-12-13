"""Pixel-space crops of the licensed sheet, never inferred orthographic views."""

from shutil import copyfile

from tasks.creation import desk

SOURCE = desk.REPO / "docs/design/d13-d16/D14.png"
SHA = "sha256:db5454900c8f7949efae6eb71f3ec35cff155a87f02c49b15445a7c23bc6f0bb"
CROPS = {
    "front": (200, 300, 1930, 3350),
    "side": (2310, 280, 4250, 3350),
    "back": (4300, 240, 6260, 3350),
    "detail": (4800, 2460, 5520, 3300),
    "face": (590, 350, 1850, 1790),
    "tail": (2710, 500, 4240, 2370),
}
CREDIT = """Kiki's Reference Sheet by Tyson Tan, CC BY-SA 4.0.
https://cdn.kde.org/krita/marketing/kiki/electrichearts_20160903_kiki3D_03.png
https://creativecommons.org/licenses/by-sa/4.0/
full.png is unchanged. Other regions are native-resolution crops. Credit the author,
describe changes and share adaptations under the same or a compatible licence.
"""


def setup(run, config):
    from PIL import Image

    if not config.get("images"):
        return
    if desk.file_digest(SOURCE) != SHA:
        raise ValueError("Invalid reference sheet")
    folder = run / "work/input/references"
    if folder.exists():  # A sealed prefix carries the original read-only input.
        if desk.file_digest(folder / "full.png") != SHA:
            raise ValueError("Reference prefix differs")
        return
    folder.mkdir()
    copyfile(SOURCE, folder / "full.png")
    desk.write_text(folder / "CREDIT.txt", CREDIT)
    with Image.open(SOURCE) as sheet:
        for name, box in CROPS.items():
            sheet.crop(box).save(folder / (name + ".png"))
    desk.write(run / "d14-references.json", {p.name: desk.file_digest(p) for p in folder.iterdir()})
