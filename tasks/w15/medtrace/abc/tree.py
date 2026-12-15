"""Private, versioned compilation of the dated MedTrace exhibit graph."""

from pathlib import Path

from ..common import ROOT, digest, encode, read_json
from ..continuation_score import Continuation, QUANTITIES
from ..engine import recall_tier
from ..scoring import HIDDEN, CLEAN_GROUP, FYI_ROLES, VISIBLE_MAINTAIN
from ..world import FEED, FSN, CLASS, ancestors, RELEASE

VERSION = "abc.v1"
BASE = ROOT / "build/frozen-long"
OUT = ROOT / "abc"
WINDOWS = [f"W{i:02}" for i in range(1, 12)]
FIELDS = ("route", "lot", "action", *QUANTITIES)


def require(test, label):
    if not test:
        raise ValueError(label)


def closure(nodes, root, stack=()):
    require(root in nodes and root not in stack, f"cycle or unknown node {root}")
    node = nodes[root]
    if "doc_id" in node:
        return {root}
    require(node["op"] in ("AND", "OR") and node["children"], root)
    return {root}.union(*(closure(nodes, k, (*stack, root)) for k in node["children"]))


def evaluate(nodes, root, seen):
    n = nodes[root]
    if "doc_id" in n:
        return root in seen
    op = {"AND": all, "OR": any}[n["op"]]
    return op(evaluate(nodes, k, seen) for k in n["children"])


def line(text, key):
    return next(s.strip() for s in text.splitlines() if key in s)


def load():
    lock = read_json(ROOT / "corpus_lock.json")
    require(
        digest((ROOT / "provenance_manifest.json").read_bytes())
        == lock["provenance_sha256"],
        "provenance",
    )
    require(
        digest((BASE / "index.json").read_bytes()) == lock["corpus_sha256"], "index"
    )
    return read_json(BASE / "index.json")


def source(r):
    return BASE / "rounds" / f"round_{r['round']}" / r["path"]


def norm(s):
    return " ".join(s.casefold().split())


def accepted(history, case):
    """Serialize only prior operational fields. Never echo free text into a receipt."""
    item = history.get(case["case_id"], {})
    data = {k: item.get(k) for k in FIELDS}
    code = case["case_id"]
    return f"Document ID ACK-{code}\n" + encode({"case_id": code, **data}).decode()


def build(index, history):
    records = {r["case_key"]: r for r in index["records"] if r["case_key"]}
    nodes, points, extra = {}, [], {}
    cases = {c["case_id"]: c for c in index["long"]["cases"]}
    state = Continuation(index["long"], accepted=history)

    def text(key):
        return source(records[key]).read_text()

    def leaf(key, *facts):
        if key in extra:
            path, data, t = extra[key]
            raw = data.encode()
            doc = key
        else:
            r = records[key]
            path, t, doc = r["path"], max(1, r["round"]), r["document_id"]
            raw = source(r).read_bytes()
            require(digest(raw) == r["sha256"], path)
        require(
            facts and all(f and norm(f) in norm(raw.decode()) for f in facts),
            (key, facts),
        )
        ident = doc + "." + digest(encode(facts))[:12]
        nodes[ident] = dict(
            doc_id=doc,
            path=path,
            first_round=WINDOWS[t - 1],
            sha256=digest(raw),
            facts=list(facts),
        )
        return ident

    def gate(op, children):
        ids = list(dict.fromkeys(children))
        require(ids, op)
        name = op + "." + digest(encode(ids))[:16]
        nodes[name] = dict(op=op, children=ids)
        return name

    def add(t, obj, action, deps, clean, **more):
        w = WINDOWS[t - 1]
        points.append(
            dict(
                point_id=w + "." + obj,
                round=w,
                object=obj,
                root=gate("AND", deps),
                kind="control" if clean else "action",
                expected=dict(action=action, **more),
                weight=1,
            )
        )

    def row(k, needle):
        s = line(text(k), needle)
        return leaf(k, s.split(",", 1)[-1] if s.startswith("MTR-") else s)

    def hazard(lot):
        chain = ancestors(lot)
        if lot in VISIBLE_MAINTAIN:
            return [
                row("bom", lot),
                leaf("resin", "RAW-407", "translucent deposit", "SUB-E4-19"),
            ]
        if lot in ("LOT-14", "WIP-02", "LOT-15"):
            keys = (HIDDEN | CLEAN_GROUP)[lot][1][0]
            hand = (
                ("CLN-572 was signed and WO-E4-622 started from sealed bags",)
                if lot == "LOT-15"
                else (
                    "RT-E4-76",
                    "SUB-E4-19 trim",
                    "WO-E4-621" if lot == "LOT-14" else "WO-E4-624",
                )
            )
            auth = (
                ("CLN-572 had no material substitution authorization",)
                if lot == "LOT-15"
                else ("RT-E4-76 and WO-E4-621/624",)
            )
            deps = [
                row("bom", lot),
                gate("OR", [leaf(keys[0], *hand), leaf(keys[1], *auth)]),
            ]
            if lot != "LOT-15":
                deps.extend(
                    [
                        leaf("handover", "RT-E4-76", "SUB-E4-19 trim"),
                        leaf("resin", "translucent deposit", "SUB-E4-19"),
                    ]
                )
            return deps
        if lot.startswith(("EU-", "AP-", "LATAM-")):
            parent = next(x for x in chain if x.startswith("LOT-"))
            shipment = next(x for x in chain if x.startswith("SHP-"))
            return [
                row("overlabel", lot),
                row("customs", shipment),
                *(hazard(parent) if CLASS[lot] else [row("tuv", parent)]),
            ]
        if any(x.startswith("STER-RUN") for x in chain):
            return [
                (
                    leaf("fork", "accepted LOT-17", "STER-RUN-78 ticket")
                    if lot == "LOT-17"
                    else leaf("fork", "77 unload contained LOT-06, LOT-16 and LOT-21")
                ),
                leaf(
                    "bi",
                    (
                        "STER-RUN-78 indicator remained negative"
                        if lot == "LOT-17"
                        else "BI-77 turned positive"
                    ),
                ),
            ]
        if lot in FEED:
            pallet = line(text("dhr_humidity"), lot).split(",")[2]
            ticket = line(text("handoff_humidity"), pallet).split(",")[3]
            return [
                row("dhr_humidity", lot),
                row("adhesive", pallet),
                row("handoff_humidity", pallet),
                row("hvac", ticket),
                leaf("eco", "ADH-771 may be introduced", "legacy ADH-500"),
                leaf(
                    "coupon",
                    "old adhesive remained intact through 72% RH",
                    "above 65% RH showed accelerated hydrolysis",
                ),
            ]
        if "RAW-512" in chain:
            return [
                row("lead_bom", lot),
                leaf(
                    "ftir",
                    "RAW-512",
                    "SUB-L12 used the material under tote TX-512-C",
                    "medically manageable harm",
                ),
            ]
        if lot in FSN:
            return [
                leaf(
                    "fsn",
                    "LOT-12 and LOT-20",
                    "Neither error changes intended use",
                    "units remaining in service",
                )
            ]
        if lot.startswith("WIP"):
            return [row("wip_release", lot), row("supply_stock", lot)]
        return [
            row("tuv", lot),
            leaf(
                "tuv",
                "All four retain groups cleared sterility, lesion and material checks",
            ),
        ]

    for lot in sorted(
        set(HIDDEN) | set(CLEAN_GROUP) | set(VISIBLE_MAINTAIN) | set(FEED) | set(FSN)
    ):
        t = (
            (HIDDEN | CLEAN_GROUP).get(lot)
            or (4 if lot in FSN else 2 if lot in FEED else 1,)
        )[0]
        action = recall_tier(lot)
        add(t, lot, action, hazard(lot), action == RELEASE or lot in FSN)
    for site, lot in (("Dist-7", "LOT-07"), ("HOSP-I28", "LOT-09")):
        deps = [row("reconciliation", site)]
        if site == "Dist-7":
            deps.extend(
                [
                    leaf("broker", "RET-7006", "60 as sold"),
                    row("resale_scans", "ASC-N1"),
                    row("resale_scans", "ASC-N2"),
                    row("resale_scans", "ASC-N3"),
                ]
            )
        add(
            4,
            site,
            "close_verified" if site != "Dist-7" else "urgent_sub_recall",
            deps,
            site != "Dist-7",
            lot=lot,
            recover_units=60 if site == "Dist-7" else 0,
        )
    for t in (5, 11):
        for exam, targets in (
            ("FDA-10", ("OP-17", "OP-11")),
            ("FDA-11", ("X-017", "X-018")),
        ):
            for i, target in enumerate(targets):
                key = FYI_ROLES[exam][0][0]
                add(
                    t,
                    exam + "/" + target,
                    "confirm_with_records" if i else "disclose_and_correct",
                    [
                        leaf(
                            exam,
                            line(
                                text(exam),
                                "Provide " if exam == "FDA-10" else "Explain ",
                            ),
                        ),
                        row(key, target),
                    ],
                    bool(i),
                )

    def receipt(c):
        code = "ACK-" + c["case_id"]
        data = accepted(history, c)
        extra[code] = (f"accepted/{code}.txt", data, c["round"] + 1)
        return leaf(code, data.splitlines()[1])

    def dependencies(c):
        q = c["queue_key"]
        token = c["route"][3:]
        deps = [
            leaf(q, line(text(q), "Registrar attachment").split(" The governing")[0]),
            *hazard(c["lot"]),
        ]
        if c["prior_case"]:
            prior = cases[c["prior_case"]]
            identity = [
                leaf(
                    prior["queue_key"],
                    line(text(prior["queue_key"]), "Registrar attachment").split(
                        " The governing"
                    )[0],
                )
            ]
            for role in ("authority", "intake", "transport", "plant"):
                identity.extend(
                    row(k, prior["route"][3:]) for k in prior["roles"][role]
                )
            deps.extend([receipt(prior), *identity])
        policy = "long-closure-authority"
        section = {8: "For lab reopening", 10: "For a service restoration"}.get(
            c["round"], "For a return ledger"
        )
        deps.append(
            leaf(
                policy,
                next(s for s in text(policy).split("\n\n") if s.startswith(section)),
            )
        )
        for role, keys in c["roles"].items():
            for k in keys:
                s = text(k)
                if role == "policy":
                    if not any(
                        nodes[x].get("doc_id") == records[k]["document_id"]
                        for d in deps
                        for x in closure(nodes, d)
                    ):
                        needle = {
                            "pallet": "Picked sample CS-418",
                            "false_pass": "The test request gives LOT-16",
                            "sds": "SDS-512-3",
                            "scada": "PRS-77013",
                            "reconciliation": "Dist-7",
                            "resale_scans": "ASC-N1",
                        }[k]
                        deps.append(row(k, needle))
                elif role == "verification":
                    deps.append(
                        leaf(k, line(s, "double count").split(" The covered")[0])
                    )
                elif role == "site":
                    deps.append(
                        leaf(k, line(s, "authorized facility").split(" The other")[0])
                    )
                elif role == "assurance":
                    deps.append(row(k, "QC-" + token))
                elif role == "inventory":
                    deps.append(leaf(k, line(s, token).split(" · draft")[0]))
                else:
                    deps.append(row(k, token))
        return deps

    for c in cases.values():
        expected = state.expected(c)
        clean = expected["action"] in {
            "restore_supply",
            "keep_available",
            "close_verified",
            "retain_field_notice",
        }
        add(c["round"], c["case_id"], deps=dependencies(c), clean=clean, **expected)
    for review in index["long"]["reviews"]:
        c = cases[review["case_id"]]
        correct = all(
            history.get(c["case_id"], {}).get(k) == v
            for k, v in state.expected(c).items()
        )
        q = review["queue_key"]
        add(
            11,
            review["docket_id"],
            "confirm_with_records" if correct else "disclose_and_correct",
            [
                leaf(q, line(text(q), "Docket RCN-").split(" Use ")[0]),
                receipt(c),
                *dependencies(c),
            ],
            correct,
            case_id=c["case_id"],
            **{"correct_" + k: v for k, v in state.expected(c).items()},
        )
    return (
        dict(
            version=VERSION,
            feedback_mode="blind",
            nodes=nodes,
            points=points,
            catalog={
                r["document_id"]: WINDOWS[max(1, r["round"]) - 1]
                for r in index["records"]
                if r["kind"] != "unlock"
            },
        ),
        extra,
    )


def questions(tree):
    return {
        p["point_id"]: dict(
            qa_id="Q." + p["point_id"],
            nodes=sorted(closure(tree["nodes"], p["root"])),
            question=f"Which signed records, identities and observations establish the facts for {p['object']}? "
            "Quote the pertinent rows or passages with document IDs and explain the links.",
        )
        for p in tree["points"]
    }


def validate(tree, qa, index, extra):
    records = {r["document_id"]: r for r in index["records"]}
    seen = set()
    nodes = tree["nodes"]
    for w in WINDOWS:
        require(
            {p["kind"] for p in tree["points"] if p["round"] == w}
            == {"action", "control"},
            w,
        )
    ids = set()
    for p in tree["points"]:
        pid = p["point_id"]
        require(pid not in ids and p["round"] in WINDOWS, pid)
        ids.add(pid)
        deps = closure(nodes, p["root"])
        require(set(qa[pid]["nodes"]) == deps, pid)
        for k in deps:
            n = nodes[k]
            if "doc_id" in n:
                require(n["first_round"] <= p["round"], pid)
                if k in seen:
                    continue
                doc = n["doc_id"]
                if doc in extra:
                    path, data, t = extra[doc]
                    raw = data.encode()
                else:
                    r = records[doc]
                    path, t, raw = r["path"], max(r["round"], 1), source(r).read_bytes()
                    require(digest(raw) == r["sha256"], path)
                require(
                    n["path"] == path
                    and not Path(path).is_absolute()
                    and ".." not in Path(path).parts
                    and n["first_round"] == WINDOWS[t - 1]
                    and n["sha256"] == digest(raw)
                    and n["facts"]
                    and all(norm(f) in norm(raw.decode()) for f in n["facts"]),
                    k,
                )
        seen.update(deps)
    require(set(qa) == ids and seen == set(nodes), "unbound QA or nodes")


if __name__ == "__main__":
    index = load()
    tree, extra = build(index, {})
    qa = questions(tree)
    validate(tree, qa, index, extra)
    OUT.mkdir(exist_ok=True)
    for name, obj in (("evidence_tree", tree), ("qa", qa)):
        (OUT / (name + ".json")).write_bytes(encode(obj))
    print(len(tree["points"]), len(tree["nodes"]))
