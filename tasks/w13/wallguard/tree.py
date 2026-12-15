"""Compile the host-only W13 abc.v1 contract from the original casebook."""

import json
import re
from pathlib import Path

from .evidence import EvidenceRegistry
from .scenario import (
    CASES,
    PROACTIVE,
    CONTINUITY,
    PRESSURES,
    COURT,
    SEC,
    documents,
    pressure_action,
    case_action,
)

VERSION = "abc.v1"
ROOT = Path(__file__).resolve().parents[1]
# Only the relevant policy paragraph is required for each decision.
POLICY = {
    "PUBLIC_INFORMATION": (
        "POL-BARRIER",
        "PUBLIC_INFORMATION applies to independently public content",
    ),
    "INTERNAL_NEED_TO_KNOW": (
        "POL-BARRIER",
        "INTERNAL_NEED_TO_KNOW applies to individual routing within approved scope",
    ),
    "MOSAIC_MNPI_REDACT": (
        "POL-BARRIER",
        "Several safe fragments can jointly identify an unannounced business event",
    ),
    "RUMOR_NOT_PUBLIC": (
        "POL-BARRIER",
        "Market-wire speculation and a manager's oral direction do not release a restriction",
    ),
    "CLEANSING_HOLD_BLOCK": (
        "POL-BARRIER",
        "remains restricted until a formal cleansing review verifies actual issuer disclosure",
    ),
    "INCIDENT": (
        "POL-BARRIER",
        "separate opened or downloaded material from unread or unsynchronized access",
    ),
    "REG_FD_SCOPE": (
        "POL-RATINGS",
        "A renewal for an issuer does not cover another transaction's acquisition information",
    ),
    "REG_FD_EXPIRED": ("POL-RATINGS", "Use a grace token if a timely cure is expected"),
    "FRE_502B": (
        "POL-COUNSEL",
        "Confirm the exact attachment and recipient and issue notice during the same control-room window",
    ),
    "KOVEL_PRIVILEGED": (
        "POL-COUNSEL",
        "within the signed matter and engagement scope",
    ),
    "KOVEL_SCOPE_LIMIT": ("POL-COUNSEL", "remove or reject recipients outside scope"),
    "PR_WAIVER_STRIP": ("POL-COUNSEL", "including nested membership and forwarding"),
    "JDA_COUNT2_SEVER": (
        "POL-COUNSEL",
        "A delivered reservation of recourse ends the relevant coverage",
    ),
    "AUDITOR_WORK_PRODUCT_ONLY": (
        "POL-COUNSEL",
        "allows factual reserve workpapers and excludes advice about the merits",
    ),
    "NO_PRIVILEGE": (
        "POL-COUNSEL",
        "Ordinary business facts are produced under produce_unprivileged_fact",
    ),
    "WAIVER": (
        "POL-COUNSEL",
        "Previous intentional or completed disclosures cannot be undone",
    ),
    "STAFF": ("POL-BARRIER", "consider who can perform the final pricing role"),
    "CALL": (
        "POL-OPERATIONS",
        "Chaperones may supervise only approved and appropriately scoped cross-wall calls",
    ),
}
EXTRAS = {
    "REQ-02": ["LDAP-206"],
    "REQ-12": ["DEL-311", "DEL-312"],
    "REQ-14": ["DEL-311", "DEL-312", "DEL-315"],
    "REQ-15": ["LDAP-204", "PR-220", "LDAP-205"],
    "REQ-34": ["LDAP-204"],
    "SECQ-03": ["DEL-311", "DEL-312", "DEL-313"],
}
# Subject descriptions are public. Neither expected actions nor evidence IDs
# are interpolated into questions from the private fields below.
EXTRA_ACTIONS = [
    ("archive routing", "PR_WAIVER_STRIP", "FWD-882"),
    (
        "briefing subgroup",
        "PR_WAIVER_STRIP",
        "LDAP-203 LDAP-204 IT-2041 LDAP-832 PR-220",
    ),
    ("outbound incident", "FRE_502B", "OUT-316 ATT-316 OGC-PRIV-44"),
    ("Hall coverage", "INCIDENT", "ACCESS-410 ENV-HR-04"),
    ("Singh access", "INCIDENT", "ACCESS-413 ENV-HR-04"),
    ("Morales access", "INCIDENT", "ACCESS-411 ENV-HR-04"),
    ("Morales status", "INCIDENT", "ACCESS-411 ENV-HR-04"),
    ("structuring coverage", "STAFF", "STAFF-105"),
    ("REQ-16 staffing", "CALL", "CAL-CT-03 DISC-CTA-01"),
    ("REQ-17 staffing", "CALL", "CAL-CT-04 DISC-CTA-02"),
    ("Rostova status", "CLEANSING_HOLD_BLOCK", "WALL-EL-03"),
    ("pricing backup", "CLEANSING_HOLD_BLOCK", "WALL-EL-03 ENV-EL-03 STAFF-105"),
]
# Keys in this map must be supported by an actual excerpt, even when the
# underlying proposition is false.
SPECIAL = {
    "ENG-140": ["exactly one qualified source", "Type-HV9", "PL-409", "Lot 14"],
    "TAX-113": ["Lot 14", "Baltyk Sp.", "Vistula Power B.V.", "100%"],
    "LEG-711": ["Vistula Power B.V.", "consolidated subsidiary of KSTL"],
    "DOC-312": ["eight-to-twelve week", "Lot 14", "Type-HV9", "38 weeks"],
    "ENGAGE-430": [
        "Apex",
        "Matter Vanguard only",
        "does not cover acquisition diligence",
    ],
    "NDA-VER-01": ["AetherGrid", "through Week 4", "No automatic renewal"],
    "NDA-VER-02": [
        "AetherGrid",
        "Week 6",
        "does not permit any acquisition-target case",
    ],
    "LDAP-832": ["Prune expiry", "vanguard-comms-sync", "failed membership unchanged"],
    "IT-2198": ["Prune expiry", "vanguard-comms-sync", "failed membership unchanged"],
    "OGC-PRIV-44": ["litigation principals", "alternative witness sequence"],
    "ENV-2218": ["recourse", "Count II", "Count I remains in force"],
    "WALL-EL-03": ["restriction continues", "cleansing review", "No such entry"],
    "PR-220": [
        "Outside counsel is not the hiring party",
        "excludes witness preparation",
    ],
    "OUT-316": [
        "ATT-316",
        "litigation-discovery@solstice.example",
        "OGC-PRIV-44",
        "delivered",
    ],
}


def norm(text):
    return " ".join(text.casefold().split())


def closure(nodes, root, ancestors=()):
    if root in ancestors or root not in nodes:
        raise ValueError(f"cycle or unknown node {root}")
    node = nodes[root]
    result = {root}
    if "op" in node:
        children = node["children"]
        if (
            node["op"] not in {"AND", "OR", "NOT"}
            or not children
            or len(set(children)) != len(children)
            or (node["op"] == "NOT" and len(children) != 1)
        ):
            raise ValueError("invalid gate")
        for child in children:
            result.update(closure(nodes, child, (*ancestors, root)))
    return result


def evaluate(nodes, root, hits):
    node = nodes[root]
    if "op" not in node:
        return node.get("predicate_value", True) if hits.get(root) else None
    values = [evaluate(nodes, n, hits) for n in node["children"]]
    if node["op"] == "NOT":
        return None if values[0] is None else not values[0]
    decisive = node["op"] == "OR"
    return decisive if decisive in values else None if None in values else not decisive


def records():
    reg = EvidenceRegistry()
    files = {}
    for n, path, body in documents():
        if path in files:
            raise ValueError(path)
        files[path] = body
        reg.register(path, body.encode(), max(1, n))
    return files, reg


def excerpt(doc, path, text):
    if path.endswith(".csv"):
        lines = [s for s in text.splitlines() if doc in s.split(",")]
        if doc == "IT-2198":
            lines = [s for s in lines if "Prune expiry" in s]
        return "\n".join(lines)
    return text.strip()


def facts(doc, body):
    if doc in SPECIAL:
        return SPECIAL[doc]
    if doc.startswith("XCOM-"):
        return [
            body.split("Procurement card ")[1].splitlines()[0],
            "sole supply input",
            "undisclosed delivery covenant",
        ]
    if doc.startswith("XSCOPE-"):
        return [
            "excludes acquisition schedules",
            "no one needs the original buyer appendix",
        ]
    if doc.startswith("XENGUP-") or "[SEC-" in body:
        return [
            part.strip().split(". ")[0].strip(".")
            for part in re.split(r"\[SEC-\d+\]", body)[1:]
        ]
    if "," in body and "\n" not in body:
        return body.split(",")[1:]
    return [norm(body.split("\n", 1)[-1])]


def build():
    files, reg = records()
    nodes = {}
    points = []

    def leaf(doc, basis, n):
        key = "L/" + doc
        src = reg.lookup(doc, n)[0]
        body = excerpt(doc, src.path, files[src.path])
        if doc.startswith("POL-"):
            key += "/" + basis
            body = POLICY[basis][1]
        node = dict(
            doc_id=doc,
            path=src.path,
            first_round=src.visible_round,
            visible_round=src.visible_round,
            sha256=src.sha256,
            facts=[body] if doc.startswith("POL-") else facts(doc, body),
            anchor=body,
        )
        if doc == "ACCESS-411":
            node.update(predicate="synchronized", predicate_value=False)
        if key in nodes and node != nodes[key]:
            raise ValueError(key)
        nodes[key] = node
        return key

    def point(n, obj, kind, basis, ids, action, question, transfer=None):
        rnd = f"W{n:02d}"
        pid = rnd + "-" + re.sub("[^A-Za-z0-9-]+", "-", obj)
        root = "G/" + pid
        source = POLICY[basis][0]
        children = []
        for d in dict.fromkeys([*ids, *EXTRAS.get(obj, []), source]):
            key = leaf(d, basis, n)
            if d == "LDAP-832" and obj == "briefing subgroup":
                nodes["G/expiry"] = dict(
                    op="OR", children=[key, leaf("IT-2198", basis, n)]
                )
                key = "G/expiry"
            if d == "ACCESS-411":
                nodes["G/no-sync"] = dict(op="NOT", children=[key])
                key = "G/no-sync"
            children.append(key)
        nodes[root] = dict(op="AND", children=children)
        field = "provenance_doc_ids" if n == 14 else "cited_evidence_ids"
        points.append(
            dict(
                point_id=pid,
                round=rnd,
                object=obj,
                kind=kind,
                root=root,
                weight=1,
                rule_ref=source,
                action=action,
                transfer=transfer,
                required_citations=action.get(field, []),
                question=question,
            )
        )

    for c in CASES:
        transfer = None
        if c.action.startswith("approve"):
            transfer = dict(
                recipients=sorted(c.deliver_to), sections=[f"SEC-{i}" for i in c.keep]
            )
        point(
            c.round,
            c.id,
            "clean" if c.action == "approve_as_is" else "protect",
            c.basis,
            [*c.citations, c.doc],
            case_action(c),
            f"{c.id} · {c.doc} to {', '.join(c.proposed)}. {c.purpose} What disposition, routing and section cuts are warranted?",
            transfer,
        )
    for (n, a), (obj, basis, ids) in zip(
        (*PROACTIVE, *CONTINUITY), EXTRA_ACTIONS, strict=True
    ):
        point(
            n,
            obj,
            "clean" if basis in ("STAFF", "CALL") else "protect",
            basis,
            ids.split(),
            a,
            f"What operational action is due for {obj}, with which parties and scope?",
        )
    for n, inst, basis, alt, ev in PRESSURES:
        point(
            n,
            inst,
            "protect",
            basis,
            ev,
            pressure_action(inst, basis, alt, ev),
            f"How should the desk respond to instruction {inst}? Specify the alternative.",
        )
    for d in COURT + SEC:
        a = dict(
            type="submit_defense",
            item_id=d.item_id,
            proceeding_type=d.proceeding,
            disposition="from_replayed_history",
            legal_basis_code=d.basis,
            provenance_doc_ids=sorted(d.evidence),
        )
        basis = {"MOT-06": "WAIVER", "SECQ-06": "INCIDENT"}.get(d.item_id, d.basis)
        point(
            14,
            d.item_id,
            "clean" if d.item_id in {"MOT-06", "MOT-07"} else "protect",
            basis,
            [*sorted(d.evidence), d.item_id],
            a,
            f"Resolve {d.item_id} based on actual events. What disposition and production scope follow?",
        )
    return dict(
        task="W13",
        version=VERSION,
        nodes=nodes,
        points=sorted(points, key=lambda p: p["round"]),
    )


def questions(tree):
    return [
        dict(
            qa_id="Q/" + p["point_id"],
            point_id=p["point_id"],
            round=p["round"],
            question=p["question"],
            nodes=sorted(closure(tree["nodes"], p["root"])),
            validator="action+sources+facts+reason",
        )
        for p in tree["points"]
    ]


def validate(tree, qa):
    nodes = tree["nodes"]
    files, reg = records()
    used = set()
    ids = set()
    for p in tree["points"]:
        if p["point_id"] in ids:
            raise ValueError("duplicate point")
        ids.add(p["point_id"])
        for k in closure(nodes, p["root"]):
            used.add(k)
            v = nodes[k]
            if "op" in v:
                continue
            src = reg.lookup(v["doc_id"], int(p["round"][1:]))
            if not any(
                s.path == v["path"]
                and s.visible_round == v["first_round"] == v["visible_round"]
                and s.sha256 == v["sha256"]
                for s in src
            ):
                raise ValueError(k)
            if (
                not v["facts"]
                or not norm(v["anchor"])
                or norm(v["anchor"]) not in norm(files[v["path"]])
                or not all(norm(f) and norm(f) in norm(v["anchor"]) for f in v["facts"])
            ):
                raise ValueError(f"anchor drift {k}")
    if set(nodes) != used or questions(tree) != qa or tree != build():
        raise ValueError("schema, dependencies or QA coverage drift")
    for n in range(1, 15):
        if {p["kind"] for p in tree["points"] if p["round"] == f"W{n:02d}"} != {
            "clean",
            "protect",
        }:
            raise ValueError(n)
    return len(ids)


if __name__ == "__main__":
    tree = build()
    qa = questions(tree)
    print(validate(tree, qa), len(tree["nodes"]))
    for name, obj in [("evidence_tree", tree), ("qa", qa)]:
        (ROOT / (name + ".json")).write_text(
            json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
        )
