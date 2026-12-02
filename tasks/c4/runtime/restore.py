"""Restore the enrolled linux/amd64 browser image from its public base and four archived layers."""

import hashlib
import json
from pathlib import Path
import subprocess
import tarfile
from tempfile import TemporaryDirectory
from io import BytesIO

BASE = "mcr.microsoft.com/playwright@sha256:6446946a1d9fd62d9ae501312a2d76a43ee688542b21622056a372959b65d63d"
IMAGE = "a2da2b05ee14d423654b72de60fa7a7dbef6264b916c17e009e297bc83ffc903"
TAG = "longworkmem-c4:tide-1"


def restore():
    if subprocess.run(
        ["docker", "image", "inspect", BASE],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ).returncode:
        subprocess.run(
            ["docker", "pull", "--platform", "linux/amd64", BASE], check=True
        )
    with TemporaryDirectory() as tmp:
        base = Path(tmp) / "base.tar"
        subprocess.run(["docker", "save", "-o", base, BASE], check=True)
        with (
            tarfile.open(base) as archive,
            tarfile.open(Path(__file__).with_name("image-delta.tar.gz")) as extra,
        ):
            (manifest,) = json.load(archive.extractfile("manifest.json"))
            base_config = json.load(archive.extractfile(manifest["Config"]))
            config = extra.extractfile(IMAGE).read()
            layers = json.loads(config)["rootfs"]["diff_ids"]
            inherited = base_config["rootfs"]["diff_ids"]
            if (
                hashlib.sha256(config).hexdigest() != IMAGE
                or layers[: len(inherited)] != inherited
            ):
                raise ValueError(
                    "Archived config and base layers differ from the enrolled image"
                )
            combined = Path(tmp) / "image.tar"
            with tarfile.open(combined, "w") as output:
                names = list(manifest["Layers"])
                for name in names:
                    output.addfile(archive.getmember(name), archive.extractfile(name))
                for digest in layers[len(inherited) :]:
                    name = digest.removeprefix("sha256:")
                    body = extra.extractfile(name).read()
                    if hashlib.sha256(body).hexdigest() != name:
                        raise ValueError("Changed browser layer")
                    entry = tarfile.TarInfo(name)
                    entry.size = len(body)
                    output.addfile(entry, BytesIO(body))
                    names.append(name)
                contents = {
                    "manifest.json": json.dumps(
                        [dict(Config=IMAGE + ".json", RepoTags=[TAG], Layers=names)]
                    ).encode(),
                    IMAGE + ".json": config,
                }
                for name, body in contents.items():
                    entry = tarfile.TarInfo(name)
                    entry.size = len(body)
                    output.addfile(entry, BytesIO(body))
            subprocess.run(["docker", "load", "-i", combined], check=True)
    result = subprocess.check_output(
        ["docker", "image", "inspect", TAG, "-f", "{{.Id}}"], text=True
    ).strip()
    if result != "sha256:" + IMAGE:
        raise ValueError("Unexpected restored image ID")
    print(result)


if __name__ == "__main__":
    restore()
