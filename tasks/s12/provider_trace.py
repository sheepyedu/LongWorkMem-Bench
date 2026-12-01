"""Deduplicate the actual provider-visible context while retaining each ordered request."""

import base64
import gzip
import hashlib
import json
from contextlib import ExitStack


def encode(value):
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()


class Inputs:
    def __init__(self, trace):
        self.trace = trace
        self.seen = set()

    def __enter__(self):
        self.files = ExitStack()
        self.items = self.files.enter_context(
            gzip.open(self.trace / "provider-items.jsonl.gz", "xb")
        )
        self.index = self.files.enter_context(
            gzip.open(self.trace / "provider-inputs.jsonl.gz", "xb")
        )
        return self

    def record(self, packet, index):
        request = json.loads(base64.b64decode(packet["body"], validate=True))
        ordered = []
        for item in request.get("input", []):
            data = encode(item)
            digest = hashlib.sha256(data).hexdigest()
            ordered.append(digest)
            if digest not in self.seen:
                self.seen.add(digest)
                self.items.write(
                    encode({"hash": digest, "first_request": index, "item": item})
                    + b"\n"
                )
        self.index.write(
            encode(
                {
                    "index": index,
                    "path": packet["path"],
                    "model": request.get("model"),
                    "items": ordered,
                    "previous_response_id": request.get("previous_response_id"),
                    "request_sha256": hashlib.sha256(encode(request)).hexdigest(),
                }
            )
            + b"\n"
        )
        self.items.flush()
        self.index.flush()

    def __exit__(self, *exc):
        return self.files.__exit__(*exc)
