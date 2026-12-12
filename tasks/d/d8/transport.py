"""Archive Responses request bodies without HTTP headers."""

import gzip
import os
from threading import Lock


def recorder(run, manifest):
    lock = Lock()
    index = 0

    def inspect(body):
        nonlocal index
        for item in [
            os.environ["OPENAI_API_KEY"],
            str(run),
            *manifest["private_markers"],
        ]:
            if item.encode() in body:
                raise ValueError("Private material in request")
        with lock:
            index += 1
            path = run / "trace" / f"d16-W{manifest['turn']:02d}-{index:05d}.json.gz"
            with gzip.open(path, "xb", compresslevel=1) as stream:
                stream.write(body)

    return inspect
