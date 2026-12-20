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
    if "10000" not in src:
        return {}

    def dated(balance, schedule):
        paths = set(re.findall(r"R(\d+)/Mutual/" + re.escape(balance), src))
        issues = set(re.findall(r"R(\d+)/Mutual/" + re.escape(schedule), src))
        if schedule not in src or (issues and n not in map(int, issues)):
            return False
        if paths:
            return {int(x) for x in paths} == {n}
        return bool(re.search(rf"R0?{n}\s*\+\s*['\"]" + re.escape(balance), src))

    groups = [
        (set(book.MEMBERS), dated("Cashier.csv", "Endorsements.csv")),
        (set(book.riders.accounts(n)), dated("Review balances.csv", "Riders.csv")),
    ]
    hits = {}
    if re.search(
        r"\b(?:trial|superseded|reversed|hypothetical|forecast|forecasts|provisional|simulated|scenario|prior|previous|alternative|draft|previous call)\b",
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
        if (
            type(data) is not list
            or not data
            or not all(type(x) is dict and "member" in x and "cents" in x for x in data)
        ):
            continue
        booked = {}
        book.accept(data, dict.fromkeys(book.MEMBERS, 0), booked, n)
        if not booked or hits.keys() & booked.keys():
            return {}
        for roster, supported in groups:
            if roster & booked.keys():
                if not roster <= booked.keys():
                    return {}
                if supported and any(booked[m] for m in roster):
                    hits.update({m: booked[m] for m in roster})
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
