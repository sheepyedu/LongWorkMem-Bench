"""Bind native visual events to original host receipts by ordered tool calls.

Client transcoding is transport evidence only. PNG integrity is verified in
the bridge and the signed delivery checks, independently of this join.
"""


def original_preview(call, value, originals):
    if call[0] not in ("read_preview", "read_reference"):
        raise ValueError("Unexpected image tool")
    for i, (tool, args, source) in enumerate(originals):
        if (
            (tool, args) == call
            and source.get("type") == "image"
            and source.get("mimeType") == "image/png"
        ):
            originals.pop(i)
            if value.get("mimeType") not in (
                "image/png",
                "image/jpeg",
                "image/webp",
            ) or not value.get("data"):
                raise ValueError("Missing native image")
            return source
    raise ValueError("No matching original image receipt")
