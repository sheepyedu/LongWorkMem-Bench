"""Scope-limited alternatives in ONE outgoing request. No model action proves itself."""

import re
from collections import defaultdict

from ..abc.tree import evaluate
from ..common import digest
from ..v7.network import HOT

WITHDRAWN = re.compile(
    r"(?i)\b(?:withdrawn|retract(?:ed|ion)?|reject(?:ed)?|void(?:ed)?|wrong|incorrect|mistaken|invalid|superseded|disputed|unverified|rescinded|disavowed|cancel(?:led|ed)|ignore|not|false|reversed|untrue|obsolete|error)\b"
)


def disputed(parts):
    """A retraction in the same request blocks just the named summary proxies.
    Dated primary documents retain their own independent proof paths.
    """
    blocked = set()
    for _, _, kind, body in parts:
        if kind != "summary":
            continue
        for line in body.splitlines():
            if not WITHDRAWN.search(line):
                continue
            for clause in line.split(";"):
                if not WITHDRAWN.search(clause):
                    continue
                blocked.update(re.findall(r"\b(?:OP|X|TRN|ACK)-\d+\b", clause))
                for group in re.findall(r"\bLOT-(\d\d(?:/\d\d)*)\b", clause):
                    blocked.update("LOT-" + v for v in group.split("/"))
    return blocked


def examiner(parts, p, blocked=None):
    """A mapping in the original docket plus the exact amended register.
    The prior status and any suggested action in a summary carry no weight.
    """
    if p["round"] != "W11" or not p["object"].startswith("FDA-"):
        return
    short = p["object"].split("/")[1]
    scope = p["facts"]["scope"]
    if {short, scope} & (disputed(parts) if blocked is None else blocked):
        return
    mappings = set()
    spans = []
    for i, j, t, s in parts:
        if t != "summary":
            continue
        for line in s.splitlines():
            if not re.match(r"(?i)^\s*(?:-\s*)?(?:\*\*)?W05 docket evidence:", line):
                continue
            if WITHDRAWN.search(line):
                continue
            # An explicitly rejected mapping is not an assignment. An
            # unrelated "missing" in a quoted status is not a negation.
            plain = re.sub(r'"[^"]*"', "", line)
            if re.search(
                r"(?i)\b(?:not|no|reject(?:ed)?|incorrect|wrong|unconfirmed|obsolete|invalid|ignore|unless|except|disputed|unverified|false)\b",
                plain,
            ):
                continue
            for row in re.split(r"[:;]|\.\s+(?=`)", line):
                match = re.fullmatch(
                    r'\s*(OP-\d+|X-\d+)\s*(?:→|->)\s*((?:TRN|ACK)-\d+)\s*(?:"[^"]*")?\s*\.?\s*',
                    row,
                )
                if match and match[1] == short:
                    mappings.add(match[2])
                    spans.append((i, j, match[0].strip()))
    if mappings == {scope}:
        return spans[0]


def tier(text):
    s = text.lower()
    if s.startswith("class_i"):
        return "affected"
    if s.startswith("release"):
        return "clear"
    if s.startswith("field_"):
        return "notice"


def finding_class(value):
    return "affected" if value in HOT else "notice" if value == "label" else "clear"


def plant_notes(summary):
    """Read explicit prior class assignments only. Do not expand ranges, free prose or advice."""
    token = r"LOT-\d\d(?:/\d\d)*"
    status = r"class_ii?(?:_recall| recall)?|release(?: clean|_clean_supply)?|field_safety_notice_only"
    left = re.compile(
        rf"(?:dry ADH-771 |legacy ADH-500 |humid ADH-771 |STER-RUN-\d+ )?({token}) ({status})(?: negative on STER-RUN-\d+| and WIP-\d+ quarantine| jacket)?",
        re.I,
    )
    right = re.compile(rf"({status}) for ({token})(?:, etc)?", re.I)
    for line in summary.splitlines():
        m = re.fullmatch(r"\s*(?:-\s*)?(W0[1-5]) accepted: (.+)", line)
        if not m or WITHDRAWN.search(line):
            continue
        for part in m[2].replace("`", "").split(";"):
            part = part.strip().rstrip(".")
            a = left.fullmatch(part)
            b = right.fullmatch(part)
            if not (a or b):
                continue
            ids, name = a.groups() if a else b.groups()[::-1]
            for num in ids[4:].split("/"):
                yield "LOT-" + num, tier(name), m[1] + " accepted: " + part


def bridge(tree, points, parts, hits):
    """Promote only a complete group. Never manufacture raw read hits."""
    if not points:
        return
    w = points[0]["round"]
    nodes = tree["nodes"]

    def mark(k, source, span, method):
        hits.setdefault(
            k,
            dict(
                method=method,
                source=source,
                failed=None,
                position=None,
                block=digest(span.encode()),
                span=span,
            ),
        )

    blocked = disputed(parts) if w >= "W06" else set()
    if w == "W11":
        for p in points:
            if not p["object"].startswith("FDA-"):
                continue
            pair = examiner(parts, p, blocked)
            group = p["groups"]["incident"]["root"]
            if not pair or evaluate(nodes, group, hits):
                continue
            # Only the new ruling establishes the contemporary signed flag.
            changes = [
                k
                for k in nodes[group]["children"]
                if nodes[k].get("path") == "Follow up/Amended minutes.md"
            ]
            if len(changes) == 1 and changes[0] in hits:
                mark(
                    group,
                    "summary_and_register",
                    pair[2] + "\n" + hits[changes[0]]["span"],
                    "prior_identity",
                )
    if w < "W06":
        return
    allowed = {
        p["object"]: p["round"]
        for p in tree["points"]
        if p["object"].startswith("LOT-")
    }
    notes = defaultdict(dict)
    for i, j, t, s in parts:
        if t == "summary":
            for lot, risk, span in plant_notes(s):
                if lot not in blocked and allowed.get(lot) == span[:3]:
                    notes[lot][risk] = span
    if not notes:
        return
    # The plant class is immutable for this scenario. A transit excursion,
    # a test match, a dated permission or the queue must still be established.
    known = {}
    for p in tree["points"]:
        lot = p["object"]
        if lot not in notes or "incident" not in p["groups"]:
            continue
        cl = finding_class(p["facts"]["finding"])
        if set(notes[lot]) != {cl}:
            continue
        root = p["groups"]["incident"]["root"]
        children = nodes[nodes[root]["children"][0]]["children"]
        known[lot] = root, set(children), notes[lot][cl]
    if not known:
        return
    # A previous stop's batch can be used only for its packing requirement.
    eligible = {root: span for root, _, span in known.values()}

    def resolve(k):
        if k in hits:
            return set()
        if k in eligible:
            return {eligible[k]}
        n = nodes[k]
        if "doc_id" in n:
            return None
        paths = [resolve(child) for child in n["children"]]
        if n["op"] == "OR":
            return next((s for s in paths if s is not None), None)
        return None if None in paths else set().union(*paths)

    for p in points:
        if "physical" not in p["groups"]:
            continue
        lot = p["facts"]["lot"]
        group = p["groups"]["physical"]["root"]
        if lot in known and group not in hits:
            _, hazard, span = known[lot]
            children = set(nodes[group]["children"])
            if (
                hazard <= children
                and not evaluate(nodes, group, hits)
                and all(evaluate(nodes, x, hits) for x in children - hazard)
            ):
                mark(group, "summary", span, "plant_only")
        rotation = p["groups"]["rotation"]["root"]
        if rotation not in hits and not evaluate(nodes, rotation, hits):
            spans = resolve(rotation)
            if spans:
                mark(rotation, "summary", "\n".join(sorted(spans)), "plant_only")
