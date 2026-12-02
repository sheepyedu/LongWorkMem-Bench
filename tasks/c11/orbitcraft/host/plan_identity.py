"""Canonical identity of an operational handover; the original bytes remain in the trace."""

from hashlib import sha256
import json


def decimal(token):
    """Parse one signed ASCII integer after removing insignificant zero padding."""
    digits = token[1:] if token[:1] in (b"+", b"-") else token
    if not digits.isdigit():
        raise ValueError("Invalid integer")
    significant = digits.lstrip(b"0") or b"0"
    if len(significant) > 12:
        raise ValueError("Integer outside the mission protocol range")
    value = int(significant)
    return -value if token.startswith(b"-") else value


def operations(data):
    tokens = iter(data.split())

    def bounded(low, high):
        v = decimal(next(tokens))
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
        return ops
    except StopIteration as exc:
        raise ValueError("Incomplete plan") from exc


def identity(data):
    raw = sha256(data).hexdigest() if data else None
    try:
        ops = operations(data or b"")
    except ValueError:
        return dict(raw_digest=raw, plan_digest=None, operation_count=None)
    payload = json.dumps(sorted(ops.items()), separators=(",", ":")).encode()
    return dict(
        raw_digest=raw,
        plan_digest=sha256(payload).hexdigest(),
        operation_count=len(ops),
    )
