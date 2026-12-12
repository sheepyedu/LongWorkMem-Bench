"""Make a self-contained interactive HTML viewer. No CDN or server required."""

from base64 import b64encode
from gzip import compress
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
from .build import br, require, desk, HERE


def create(run, destination):
    m = desk.load(run, "d1")
    desk.verify(run, m)
    if m["case"] != "d05" or m["sealed"] != 8:
        raise ValueError("Need the sealed D05 model")
    source = run / "snapshots/8"
    glb = (source / "exports/cat.glb").read_bytes()
    with TemporaryDirectory(prefix="d05-preview-") as tmp:
        result = br._run(
            m["image"],
            source,
            HERE / "src/occlusion.py",
            output=Path(tmp),
            prefix="d05-preview",
            scene=br.NO_SCENE,
            timeout=320,
        )
        require("Preview lighting", result)
        ao = (Path(tmp) / "light.bin").read_bytes()
    document = (HERE / "web/template.html").read_text()
    for name in ("style.css", "player.js"):
        document = document.replace("{{" + name + "}}", (HERE / "web" / name).read_text())
    packed = b64encode(compress(glb + ao, compresslevel=9, mtime=0)).decode()
    destination.write_text(document.replace("{{bytes}}", packed))
    print(destination, destination.stat().st_size, "bytes")


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("run", type=Path)
    args.add_argument("destination", type=Path)
    a = args.parse_args()
    create(a.run.resolve(), a.destination)
