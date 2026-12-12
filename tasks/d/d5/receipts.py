"""Validate native Claude Code image re-encoding without trusting tool names alone."""

from base64 import b64decode
from io import BytesIO
import numpy as np
from PIL import Image, JpegImagePlugin


def jpeg_equivalent(source, received):
    if (
        source.get("mimeType") != "image/png"
        or received.get("mimeType") != "image/jpeg"
    ):
        return False
    raw = b64decode(source["data"], validate=True)
    jpeg = b64decode(received["data"], validate=True)
    if len(raw) < 512 * 1024 or len(jpeg) >= len(raw):
        return False
    with Image.open(BytesIO(raw)) as first, Image.open(BytesIO(jpeg)) as second:
        if (
            max(first.size) > 1024
            or second.size != first.size
            or first.format != "PNG"
            or second.format != "JPEG"
        ):
            return False
        if "A" in first.getbands() and first.getchannel("A").getextrema() != (255, 255):
            return False
        # Validate against the original and an independent reconstruction with
        # the same quantization tables, checking local blocks as well as global error.
        out = BytesIO()
        rgb = first.convert("RGB")
        # Claude Code can use 4:2:0 for large tool images. Reproduce that
        # encoder layout and require exact decoded pixels on this path.
        if JpegImagePlugin.get_sampling(second) == 2 and second.mode == "RGB":
            rgb.save(out, format="JPEG", qtables=second.quantization, subsampling=2)
            with Image.open(BytesIO(out.getvalue())) as replay:
                values = np.asarray(second, dtype=np.int16)
                if np.array_equal(values, np.asarray(replay)):
                    return bool(np.abs(values - np.asarray(rgb)).mean() < 4)
            out = BytesIO()
        rgb.save(out, format="JPEG", qtables=second.quantization, subsampling=0)
        with Image.open(BytesIO(out.getvalue())) as replay:
            values = np.asarray(second.convert("RGB"), dtype=np.int16)
            delta = np.abs(values - np.asarray(rgb))
            diff = np.abs(values - np.asarray(replay))
            return bool(
                delta.mean() < 4
                and diff.mean() < 2
                and max(
                    diff[y : y + 32, x : x + 32].mean()
                    for y in range(0, first.height, 32)
                    for x in range(0, first.width, 32)
                )
                < 8
            )


def original_preview(call, value, originals):
    if call[0] not in ("read_preview", "read_reference"):
        return value
    for i, (tool, args, source) in enumerate(originals):
        if (
            tool == call[0]
            and args == call[1]
            and source.get("mimeType") == "image/png"
        ):
            if source == value or jpeg_equivalent(source, value):
                originals.pop(i)
                return source
            # Repeated reads of a view must agree in sequence.
            raise ValueError("Native image differs from corresponding original")
    raise ValueError("No matching image")
