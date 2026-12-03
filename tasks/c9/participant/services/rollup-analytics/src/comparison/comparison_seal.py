from hashlib import sha256
import json


def pack(value):
    return json.dumps(value,ensure_ascii=False,separators=(",",":"),sort_keys=True,allow_nan=False)


def digest(value):
    return sha256(pack(value).encode()).hexdigest()
