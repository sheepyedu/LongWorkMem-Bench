"""Exact pixel witnesses for a signed studio scene that was saved again."""

from pathlib import Path
import re

from tasks.c1.runstate import mounted_temporary_directory
from tasks.creation import desk
from tasks.d.d1.blender_runtime import artifact

from .runtime import SCENE, invoke, view_path


def pixels(path):
    from PIL import Image

    try:
        if path and path.stat().st_size <= 16_000_000:
            with Image.open(path) as img:
                if img.format == "PNG" and img.size == (1024, 1024):
                    return desk.digest(img.convert("RGBA").tobytes())
    except (ValueError, OSError, SyntaxError, Image.DecompressionBombError):
        pass
    return None


def render_pixels(image, work, payload):
    with mounted_temporary_directory(prefix="d15-witness-") as out:
        result = invoke(image, work, "render.py", out, payload)
        name = Path(view_path(payload["subject"], payload["views"][0])).name
        return None if result["status"] else pixels(artifact(out, name))


def witnessed(run, path, receipt, subject, view, image, cache, renderer, *, index=7):
    work = run / "snapshots" / str(index)
    scene = artifact(work, SCENE)
    if not path or not scene or not isinstance(receipt, dict):
        return False
    original = receipt.get("scene_sha256")
    if (
        not isinstance(original, str)
        or not re.fullmatch("sha256:[0-9a-f]{64}", original)
        or receipt
        != dict(
            subject=subject,
            view=view,
            resolution=1024,
            scene_sha256=original,
            sha256=desk.file_digest(path),
        )
    ):
        return False
    current = desk.file_digest(scene)
    if original == current:
        return True
    # An ordinary pack/save changes the file hash. The submitted PNG must still
    # be the signed file, and the sealed W07 scene must reproduce every pixel.
    if scene.stat().st_size > 128_000_000:
        return False
    key = (subject, view) if index == 7 else (subject, view, current)
    if key not in cache:
        payload = dict(subject=subject, views=[view], resolution=1024)
        cache[key] = renderer(image, work, payload)
    return cache[key] is not None and cache[key] == pixels(path)
