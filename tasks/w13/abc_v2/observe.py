"""Request-level measurement. No outcome is used in matching evidence."""

import json
import re
from .cases import route, sha


def match(node, ref, text):
    # Each reported fact must travel with its source identifier on the same
    # line. Reordered fields and spacing count only in the equivalent channel.
    for m in re.finditer(r"[^\n]+", text):
        line = m.group()
        if node["line"] in line:
            return "original", node["line"], m.start() + line.index(node["line"])
        if len(line) > 900 or not re.search(
            r"(?<![\w-])" + re.escape(ref) + r"(?![\w-])", line, re.I
        ):
            continue
        # Do not pool separate records, inferred conclusions or ambiguous negations.
        if len(set(re.findall(r"REF-[0-9A-F]{7}", line, re.I))) != 1 or re.search(
            r"\b(not|never|incorrect|false)\b", line, re.I
        ):
            continue
        pairs = re.findall(r"\b([a-zA-Z_]+)\s*=\s*([a-zA-Z0-9_.:-]+)", line)
        expected = [tuple(s.split("=", 1)) for s in node["fields"]]
        if sorted(pairs) == sorted(expected):
            return "fields", line, m.start()
    return None


def matches(c, sources):
    hits = {}
    mentions = set()
    for event in sources:
        for ref, node in c["leaves"].items():
            if ref in event["text"]:
                mentions.add(ref)
            res = match(node, ref, event["text"])
            if res and (ref not in hits or hits[ref]["method"] != "original"):
                method, slice_, pos = res
                hits[ref] = {
                    **{k: v for k, v in event.items() if k != "text"},
                    "slice": slice_,
                    "offset": pos,
                    "method": method,
                }
    return hits, sorted(mentions - set(hits))


def path(c, hits):
    return (
        [next(k for k in g if k in hits) for g in c["groups"]] if route(c, hits) else []
    )


def sufficient(c, hits):
    return int(route(c, hits))


def grade_a(c, response):
    sources = (response or {}).get("sources", {}) if isinstance(response, dict) else {}
    if not isinstance(sources, dict):
        sources = {}
    hits = {}
    for ref, v in sources.items():
        if ref in c["leaves"] and isinstance(v, str):
            z = match(c["leaves"][ref], ref, v if ref in v else ref + " | " + v)
            if z:
                hits[ref] = {"method": z[0], "slice": z[1]}
    return dict(
        score=sufficient(c, hits),
        hits=hits,
        missing=[g for g in c["groups"] if not set(g) & set(hits)],
    )


def signals(c, events, idx, submit=None):
    # Index by request order (never pick a point by matching the final answer).
    if idx is None:
        return dict(first=None, submit=submit, B=None, retention=None, to_submit=None)
    first = events[idx]
    prefix = events[:idx]
    early = [e for e in prefix if e["path"]]
    prev = early[0] if early else None
    now = int(bool(first["path"]))
    last = next((e for e in events if e["id"] == submit), None)
    sub = int(bool(last["path"])) if last else None
    union = set().union(*(e["hits"] for e in events[: idx + 1]))
    return dict(
        first=first["id"],
        submit=submit,
        B=now,
        original=first["original"],
        B_submit=sub,
        first_full=prev["id"] if prev else first["id"] if now else None,
        simultaneous=bool(early or now),
        cumulative=sufficient(c, union),
        at_first_only=bool(now and not early),
        retention=now if early else None,
        to_submit=sub if now and last and first["id"] != submit else None,
        changed_path=bool(now and sub and last["path"] != first["path"]),
    )


def intervention(c, b, j):
    if j["effect"] and j["strict"]:
        return None
    if j["effect"] and j["intent"] == 1 and not j["cite"]:
        return "citations"
    if b is None:
        return "unknown"
    if not b and (not j["effect"] or j["intent"] == 0):
        return "supplement"
    if j["intent"] == 1 and not j["effect"]:
        return "execute"
    if j["intent"] == 0 and b:
        return "decision"
    return "unknown"
