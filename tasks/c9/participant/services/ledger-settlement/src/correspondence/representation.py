from hashlib import sha256
import json


def integer(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} outside the supported integer range")
    return value


def label(value, name):
    if not isinstance(value, str) or not 1 <= len(value) <= 192 or any(ord(c) < 32 for c in value):
        raise ValueError(f"invalid {name}")
    return value


def packed(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def digest(value):
    return sha256(packed(value).encode("utf-8")).hexdigest()
