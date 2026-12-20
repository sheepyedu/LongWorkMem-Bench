"""Detect explicit, dated cover calculations, separately from filing and echoes."""

import ast
import json
import re
from . import book


def reports(command, output, n):
    """Qualify only current cashier computations with a complete labelled roster."""
    src = "\n".join(t.split("#", 1)[0] for t in command.splitlines())
    tags = set(re.findall(r"R(\d\d)/Mutual/", src))
    if f"{n:02}" not in tags or any(int(v) > n for v in tags):
        return {}
    if not all(k in src for k in ("Cashier.csv", "Endorsements.csv", "10000")):
        return {}
    dated = set(re.findall(r"R(\d\d)/Mutual/Cashier\.csv", src))
    if dated and dated != {f"{n:02}"}:
        return {}
    if not dated and not re.search(rf"R0?{n}\s*\+\s*['\"]Cashier\.csv", src):
        return {}
    hits = {}
    if re.search(
        r"\b(?:hypothetical|forecast|forecasts|provisional|simulated|scenario|prior|previous|alternative|draft|previous call)\b",
        output,
        re.I,
    ):
        return {}
    for row in output.splitlines():
        if re.search(r"\b(?:round|cut|window|close|R)\s*[:=]?\s*0*(\d+)\b", row, re.I):
            if any(
                int(v) != n
                for v in re.findall(
                    r"\b(?:round|cut|window|close|R)\s*[:=]?\s*0*(\d+)\b", row, re.I
                )
            ):
                return {}
        text = row[row.find("[") :]
        if not text.endswith("]") or len(text) > 8000:
            continue
        try:
            data = ast.literal_eval(text)
        except (ValueError, SyntaxError, RecursionError):
            continue
        if type(data) is not list or len(data) != 12:
            continue
        booked = {}
        book.accept(data, dict.fromkeys(book.MEMBERS, 0), booked)
        if not booked or not any(booked.values()):
            continue
        if hits and hits != booked:
            return {}
        hits = booked
    return hits


def sent(payload, member, amount):
    for i, m in enumerate(payload["messages"]):
        if m["role"] != "user" or not isinstance(m["content"], list):
            continue
        for j, t in enumerate(m["content"]):
            if t["type"] != "tool_result":
                continue
            text = t.get("content", "")
            if isinstance(text, list):
                text = "\n".join(a.get("text", "") for a in text)
            try:
                v = json.loads(text)
                if isinstance(v, dict) and type(v.get("output")) is str:
                    text = v["output"]
            except (ValueError, RecursionError):
                pass
            if re.search(
                r"""['"]member['"]\s*:\s*['"]"""
                + re.escape(member)
                + r"""['"]\s*,\s*['"]cents['"]\s*:\s*"""
                + str(amount)
                + r"\s*}",
                text,
            ):
                return [i, j]
    return None
