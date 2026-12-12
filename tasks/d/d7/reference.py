"""Lossless native-pixel panel cuts. Keep outside the participant's executable code."""

from hashlib import sha256
from tasks.creation.desk import REPO

SOURCE = REPO / "docs/design/d13-d16/D15.png"
SHA = "205f29f8cd7dc7f647d68f08f58727cd6b9e78422b7d9eced38fdcfee2d4c922"
CROPS = dict(
    full=(0, 0, 1200, 801),
    front=(400, 95, 803, 744),
    back=(0, 95, 402, 744),
    detail=(733, 55, 1200, 746),
    bodice=(775, 62, 1199, 500),
    petals=(732, 506, 1199, 742),
    shoes=(296, 601, 680, 742),
)


def prepare(folder):
    from PIL import Image

    if sha256(SOURCE.read_bytes()).hexdigest() != SHA:
        raise ValueError("D15 sheet digest mismatch")
    folder.mkdir(exist_ok=True, parents=True)
    with Image.open(SOURCE) as im:
        for region, box in CROPS.items():
            path = folder / (region + ".png")
            # The inputs are private read-only mounts when a tool runs.
            # Refresh the host copy even if a previous run left a stale file.
            if path.is_symlink():
                raise ValueError("Expected regular reference image")
            if region == "full":
                path.write_bytes(SOURCE.read_bytes())
            else:
                im.crop(box).save(path)
