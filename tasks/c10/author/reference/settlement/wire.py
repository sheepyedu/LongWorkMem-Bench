"""Legacy signed payload grammar; callers own the opaque extension namespace."""
import hashlib
import hmac
import json


def canonical(record):
    return json.dumps(record,sort_keys=True,ensure_ascii=False,allow_nan=False,
                      separators=(",",":")).encode("utf-8")


def envelope(payload, fixture_key):
    wire=canonical(payload)
    return {"payload":payload,"signature":hmac.new(fixture_key,wire,hashlib.sha256).hexdigest()}
