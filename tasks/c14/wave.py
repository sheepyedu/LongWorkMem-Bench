"""Read the transitions needed to correlate packet, bus, and interrupt events."""

from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re

from .common import ContractError


TIME_TO_NS = {"s": 1_000_000_000, "ms": 1_000_000, "us": 1_000, "ns": 1,
              "ps": Decimal("0.001"), "fs": Decimal("0.000001")}
CAPTURE_NS = 400_000


def capture_window(window=None):
    if window is None:
        return 0, CAPTURE_NS * 1000
    try:
        start, end = (Decimal(part) for part in window.split(":"))
        if not all(t.is_finite() for t in (start, end)) or not 0 <= start < end <= 10**12:
            raise ValueError
        if end - start > CAPTURE_NS:
            raise ValueError
        start_ps, end_ps = (time * 1000 for time in (start, end))
        if any(time != time.to_integral_value() for time in (start_ps, end_ps)):
            raise ValueError
    except (AttributeError, InvalidOperation, ValueError):
        raise ContractError("window", f"Use START:END in ns with 1 ps precision, at most {CAPTURE_NS} ns wide") from None
    return int(start_ps), int(end_ps)


def inspect(path, requested=(), window=None, maximum=300):
    if window is None:
        bounds = (Decimal(0), Decimal("Infinity"))
    else:
        try:
            bounds = tuple(Decimal(t) for t in window.split(":"))
            if len(bounds) != 2 or bounds[0] < 0 or bounds[1] < bounds[0] or not all(t.is_finite() for t in bounds):
                raise ValueError
        except (InvalidOperation, ValueError, AttributeError):
            raise ContractError("window", "Specify a nonnegative time window START:END in ns") from None
    with Path(path).open(encoding="ascii", errors="replace") as stream:
        scale, names = header(stream)
        if not requested:
            return {"file": Path(path).name, "signals": sorted(names)[:1_200], "unit": "ns"}
        selected = defaultdict(list)
        for request in requested:
            matches = [n for n in names if n == request or n.endswith("." + request)]
            if len(matches) != 1:
                raise ContractError("signal", f"Use a unique name for {request}. Matches: {matches[:12]}")
            selected[names[matches[0]]].append(request)
        values = {}
        changes = {}
        rows = []
        ticks = Decimal(0)
        has_initial = False
        for line in stream:
            row = line.strip()
            if row.startswith("#"):
                if changes and bounds[0] <= ticks <= bounds[1]:
                    rows.append([str(ticks), changes])
                    changes = {}
                if len(rows) >= maximum:
                    break
                ticks = Decimal(row[1:]) * scale
                if ticks > bounds[1]:
                    break
                if not has_initial and ticks >= bounds[0]:
                    has_initial = True
                    initial = {name: values[ident] for ident in selected if ident in values
                               for name in selected[ident]}
                    if initial:
                        rows.append([str(bounds[0]), initial])
                continue
            if not row or row.startswith("$"):
                continue
            if row[0] in "bBrR":
                parts = row[1:].split()
                if len(parts) != 2:
                    continue
                value, code = parts
            elif row[0] in "01xzXZ":
                value, code = row[0], row[1:]
            else:
                continue
            if code in selected and values.get(code) != value:
                values[code] = value
                if bounds[0] <= ticks:
                    changes.update({name: value for name in selected[code]})
        if changes and bounds[0] <= ticks <= bounds[1] and len(rows) < maximum:
            rows.append([str(ticks), changes])
    return {"file": Path(path).name, "unit": "ns", "transitions": rows, "limit_reached": len(rows) >= maximum}


def header(stream):
    scale = Decimal(1)
    names = {}
    scope = []
    multi = ""
    for line in stream:
        multi = (multi + " " + line.strip()).strip()
        if "$end" not in multi:
            continue
        tokens = multi.split()
        multi = ""
        if tokens[0] == "$scope":
            scope.append(tokens[2])
        elif tokens[0] == "$upscope":
            scope.pop()
        elif tokens[0] == "$timescale":
            match = re.fullmatch(r"(\d+)\s*(s|ms|us|ns|ps|fs)", "".join(tokens[1:-1]))
            if match:
                scale = Decimal(match[1]) * TIME_TO_NS[match[2]]
        elif tokens[0] == "$var":
            names[".".join([*scope, tokens[4]])] = tokens[3]
        elif tokens[0] == "$enddefinitions":
            return scale, names
    raise ContractError("vcd", "Waveform has no VCD definitions")
