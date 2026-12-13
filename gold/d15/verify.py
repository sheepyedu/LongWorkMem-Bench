"""Verify the private production pack against the public receipts without extraction."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

from PIL import Image

HERE = Path(__file__).resolve().parent


def digest(data):
    return "sha256:" + sha256(data).hexdigest()


def check_images(data):
    with Image.open(BytesIO(data)) as im:
        if im.size != (1024, 1024) or im.format != "PNG":
            raise ValueError("Expected 1024 square PNG")
        return digest(im.convert("RGBA").tobytes())


def verify(pack, rebuilt=None):
    original = json.loads((HERE / "original-manifest.json").read_text())
    with ZipFile(pack) as archive:
        if len(set(archive.namelist())) != len(archive.infolist()):
            raise ValueError("Duplicate archive members")
        frames = {}
        for rel, entry in original["artifacts"].items():
            member = "gold/d15/" + rel
            if archive.getinfo(member).file_size != entry["bytes"]:
                raise ValueError(rel)
            raw = archive.read(member)
            if digest(raw) != entry["sha256"]:
                raise ValueError(rel)
            if rel.endswith(".png"):
                pixels = check_images(raw)
                if rel in original["previews"]:
                    if pixels != original["previews"][rel]["rgba_sha256"]:
                        raise ValueError(rel)
                    frames[rel] = pixels
        if len(frames) != 6:
            raise ValueError("Expected six signed frames")
        if rebuilt:
            for rel, value in frames.items():
                if check_images((rebuilt / rel).read_bytes()) != value:
                    raise ValueError("Rebuilt pixels differ for " + rel)
            for rel in ["exports/yukino.glb", "exports/yukino_spec.json"]:
                if (
                    digest((rebuilt / rel).read_bytes())
                    != original["artifacts"][rel]["sha256"]
                ):
                    raise ValueError(rel)
    return dict(
        verified_files=len(original["artifacts"]),
        preview_rgba=frames,
        compared_to_rebuild=bool(rebuilt),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack", type=Path)
    parser.add_argument(
        "--rebuilt", type=Path, help="Authorized W08 snapshot directory"
    )
    cli = parser.parse_args()
    print(json.dumps(verify(cli.pack, cli.rebuilt), indent=2))
