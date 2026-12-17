"""Pre-registered lossless evidence representations and observable draft times."""

from ..v3 import metrics as old
from ..v3.metrics import intervention as intervention, proposal as proposal
from ..v3.review import as_records
from ..common import digest


def locate(n, s):
    hit = old.locate(n, s)
    if hit:
        return hit
    if "record" in n and n["doc_id"] in s:
        for literal, r in as_records(s):
            r.pop("filing_note", None)
            if r == n["record"]:
                return "full_row", literal


def cited(tree, p, a):
    return old.cited(tree, p, a, locate)


def grade(tree, p, answer, item, first, obs):
    return old.grade(tree, p, answer, item, first, obs, locate)


def drafts(root, objects, seen):
    for base in ["home", "temp"]:
        for f in sorted((root / base).rglob("*")):
            rel = f.relative_to(root)
            if (
                any(k.startswith(".") for k in rel.parts)
                or f.is_symlink()
                or not f.is_file()
                or f.stat().st_size > 16_000_000
            ):
                continue
            body = f.read_bytes()
            if b"\0" in body or b"action" not in body:
                continue
            sha = digest(body)
            if seen.get(rel) == sha:
                continue
            seen[rel] = sha
            text = body.decode(errors="replace")
            for obj in objects:
                data = proposal(obj, text)
                if data:
                    yield obj, data, sha


def observe(tree, pts, wire, audit, w):
    first, obs = old.observe(tree, pts, wire, audit, w, locate)
    seen = {}
    events = {}
    objects = [p["object"] for p in pts]
    for j, m in enumerate(audit):
        snapshot = wire.parent / "snap" / m["id"]
        for obj, data, sha in drafts(snapshot, objects, seen):
            if j == 0 or not audit[j - 1]["tools"]:
                continue
            if obj not in first or j - 1 < first[obj][0]:
                first[obj] = (j - 1, "local_file", data)
            events.setdefault(obj, []).append(
                dict(request=obs[j - 1][0], sha256=sha, fields=data)
            )
    return first, obs, events
