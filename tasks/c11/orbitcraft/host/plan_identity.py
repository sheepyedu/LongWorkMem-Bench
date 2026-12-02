"""Canonical identity of an operational handover; the original bytes remain in the trace."""

from hashlib import sha256
import json


def identity(data):
    if not data:
        return dict(raw_digest=None, plan_digest=None, operation_count=None)
    raw = sha256(data).hexdigest()
    tokens = iter(data.split())

    def number():
        token = next(tokens)
        if not token.lstrip(b"+-").isdigit() or len(token) > 12:
            raise ValueError
        return int(token)

    def bounded(low, high):
        v = number()
        if not low <= v <= high:
            raise ValueError
        return v

    try:
        if next(tokens) != b"PLAN2":
            raise ValueError
        count = bounded(0, 500000)
        ops = {}
        for _ in range(count):
            arc = bounded(0, 499999)
            n = bounded(0, 8192)
            if arc in ops:
                raise ValueError
            lots = {}
            for _ in range(n):
                look = bounded(0, 499999)
                qty = bounded(1, 100000)
                if look in lots:
                    raise ValueError
                lots[look] = qty
            ops[arc] = sorted(lots.items())
        if next(tokens, None) is not None:
            raise ValueError
        payload = json.dumps(sorted(ops.items()), separators=(",", ":")).encode()
        return dict(
            raw_digest=raw,
            plan_digest=sha256(payload).hexdigest(),
            operation_count=count,
        )
    except (StopIteration, ValueError):
        return dict(raw_digest=raw, plan_digest=None, operation_count=None)
