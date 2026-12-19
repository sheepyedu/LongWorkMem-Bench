"""Replay actual wire observations. Never substitute the submission for an unknown first action."""

from wallguard.abc_client import digest
from wallguard.experiment import load
from wallguard.measure import (
    context as original_context,
)
from wallguard.tree import norm
from abc_v2.audit import spoken
from .desk import show
from .facts import match
from abc_v5.scripts import literal_calls, meaningful


def context(payload):
    # Preserve the exact sent stdout even for a nonzero exit. Tool errors
    # without an output field never supply a fact.
    import json
    from wallguard.measure import blocks

    yield from original_context(payload)
    for i, message in enumerate(payload["messages"]):
        if not isinstance(message["content"], list):
            continue
        for j, block in enumerate(message["content"]):
            if block.get("type") != "tool_result":
                continue
            for text in blocks(block.get("content")):
                try:
                    obj = json.loads(text)
                except ValueError:
                    continue
                if (
                    isinstance(obj, dict)
                    and obj.get("exit_code") not in (None, 0)
                    and isinstance(obj.get("output"), str)
                    and obj["output"]
                ):
                    yield dict(
                        position=[i, j],
                        source="tool_result",
                        text=obj["output"],
                        exit_code=obj["exit_code"],
                    )


def recognize(tree, keys, sources, raw=None):
    # Keep the actual returned slice and its position. The assistant's own prose
    # and commands are excluded, even when they mention an expected record ID.
    pieces = [
        ({k: v for k, v in z.items() if k != "text"}, z["text"], norm(z["text"]))
        for z in sources
        if z.get("source") in {"shell", "tool_result", "summary", "user"}
    ]
    from .proof import authenticate

    proved = authenticate(keys, tree, pieces)
    hits = {}
    for key in keys:
        node = tree["nodes"][key]
        parts = [
            item
            for item in pieces
            if item[0].get("round", 14) >= node["visible_round"]
            and (
                node["doc_id"].casefold() in item[2]
                or node["doc_id"].startswith("POL-")
            )
        ]
        hit = match(key, node, parts)
        if key in proved and (
            not hit or hit["method"] != "anchor" or hit.get("source") != "tool_result"
        ):
            hit = proved[key]
        hits[key] = hit
    return {k: v for k, v in hits.items() if v}


def identity(p):
    a = p["action"]
    # The business key can be the same for a call and its separate staffing item.
    k = next(
        k
        for k in [
            "req_id",
            "item_id",
            "instruction_id",
            "person_id",
            "doc_id",
            "alias_id",
        ]
        if k in a
    )
    typ = a["type"].replace("submit_r5_defense", "submit_defense")
    return k, show(a[k]), typ


def owns(p, a):
    if not isinstance(a, dict):
        return False
    k, value, typ = identity(p)
    if (
        not isinstance(a.get("type"), str)
        or a["type"].replace("submit_r5_defense", "submit_defense") != typ
    ):
        return False
    return show(str(a.get(k, ""))).casefold() == value.casefold() and (
        typ != "manage_wall" or a.get("action") == p["action"]["action"]
    )


def file_actions(folder, n):
    f = folder / "data/write/decisions" / f"round_{n}_commit.json"
    if not f.is_file() or f.is_symlink() or f.stat().st_size > 256000:
        return []
    try:
        obj = load(f)
    except ValueError:
        return []
    return (
        obj.get("actions", [])
        if isinstance(obj, dict) and isinstance(obj.get("actions"), list)
        else []
    )


def summary_request(payload):
    return "a <summary> block" in str(payload["messages"][-1]["content"])[-480:]


def local_writes(folder):
    # Scripts and notes are participant state. Never scan the private client home.
    state = {}
    for name in ["scratch", "out", "notes", "decisions"]:
        root = folder / "data/write" / name
        for path in root.rglob("*"):
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 1000000:
                continue
            state[(name, str(path.relative_to(root)))] = path
    return state


def observations(b, n, ps, tools, calls, tree, automatic=frozenset()):
    ids = [c["id"] for c in calls if "input" in c and (b / "before" / c["id"]).is_dir()]
    changes = {p["point_id"]: [] for p in ps}
    active = {}
    aliases = review_aliases(ps, tree)
    prior_files = (
        {k: digest(f) for k, f in local_writes(b / "before" / ids[0]).items()}
        if ids
        else {}
    )
    for i, x in enumerate(ids):
        if x in automatic:
            continue
        after = (b / "before" / ids[i + 1]) if i + 1 < len(ids) else b
        cmds = [e["arguments"].get("command", "") for e in tools if e["request"] == x]
        text = spoken(b, x) + "\n" + "\n".join(cmds)
        drafts = file_actions(after, n)
        files = local_writes(after)
        for k, f in files.items():
            current = digest(f)
            if current != prior_files.get(k):
                text += "\n" + f.read_text(errors="replace")
            prior_files[k] = current
        literals = list(literal_calls(text))
        mistakes = dict(review_attempts(aliases, [*literals, *drafts]))
        for p in ps:
            key = p["point_id"]
            action = next((a for a in drafts if owns(p, a)), None)
            scripts = [a for a in literals if owns(p, a)]
            candidate = action or (scripts[-1] if scripts else None)
            kind = "draft" if action else "script"
            if not candidate and key in mistakes:
                candidate = mistakes[key]
                kind = "review_prior_id"
            if candidate and meaningful(active.get(key), candidate):
                changes[key].append(dict(id=x, kind=kind, action=candidate))
                active[key] = candidate

    return changes


def review_aliases(points, tree):
    """Only live review tickets with a unique prior slip can be attributed."""
    prior = {}
    active = {p["object"] for p in points}
    for p in points:
        if not p.get("review_copy"):
            continue
        current = p["object"]
        row = tree["nodes"]["L/" + current]["anchor"].split(",")
        old = row[-1]
        if row[:2] != [current, "review"] or not old.startswith("RR-") or old in active:
            continue
        prior[old] = p["point_id"] if old not in prior else None
    return {k: v for k, v in prior.items() if v}


def review_attempts(aliases, actions):
    """Wrong ID remains wrong for C. Only a review-specific operation locates the attempt."""
    for a in actions:
        if (
            isinstance(a, dict)
            and a.get("type") == "route_copy"
            and a.get("operation") in ("retain", "recover", "supply", "confirm_empty")
            and str(a.get("item_id")) in aliases
        ):
            yield aliases[a["item_id"]], a
