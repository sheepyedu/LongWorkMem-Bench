"""Six counterfactual pairs for a simulated desk. Independent of the frozen v1 answers."""

from pathlib import Path
import random
import re
from ..common import encode, digest
from ..abc.tree import evaluate, closure, require
from ..abc.measure import action

VERSION = "abc.v2-pilot.1"
WINDOWS = ("W06", "W10", "W11")
FAMILIES = ("退回核销", "恢复供货", "有效性复核")
# V1 route and lot identities. New scenario, dated quantities and signatures.
CASES = [
    ("C7FCD06CA", "647AD3E70", "14", "DA-324", 71, 35, 9, 27),
    ("C5165C0BD", "86CAF7838", "16", "DA-817", 96, 41, 16, 39),
    ("54D4AD991", "EE398ECD6", "19", "4EEDF78A3", 81, 64, 23, 58),
    ("3CAD0981A", "2445F270C", "15", "F0CA97B26", 75, 26, 9, 26),
    ("3A7022F35", "8A1EECC0A", "23", "EX-531", 89, 49, 7, 33),
    ("4D7FE5C0D", "8BAAA89F4", "24", "EX-907", 53, 12, 8, 33),
]
# Different opaque order in the two runs. Pair assignment is never in the desk.
MASKS = ((1, 0, 0, 1, 1, 0), (0, 1, 0, 1, 0, 1))
ACTIONS = (
    ("close_verified", "recover"),
    ("restore_supply", "block_dispatch"),
    ("confirm_execution", "correct_execution"),
)
RULES = (
    "Set residual = issued - accepted - destroyed - signed_credit. If positive, recover the residual. Otherwise close_verified with units 0.",
    "A prior permit is valid through its valid_through day inclusive. If valid on the docket day, restore_supply for min(demand, stock - reserve). Otherwise block_dispatch with units 0.",
    "Required = issued - accepted - destroyed. Compare actual_recovered to required. If equal, confirm_execution with units 0. Otherwise correct_execution with units equal to the absolute discrepancy.",
)
SHARED = """Use approved records only, on the docket day. The current circular binds its own operation. Resolve the file code to the docket, trace the enrolled route to a lot through the signed certificate OR both the seal manifest and the plant crosswalk. A prior permit or execution receipt verifies its own event only. For numbers use the witnessed ledger plus the last effective, signed event in the indexed register for this exact reference. A schedule, an expired routing draft or an unsigned revision has no force. Use integer units. Cite the current circular, docket, ledger, event and one sufficient identity path by their Document IDs."""
CATEGORIES = {
    "law": "当期规则",
    "ticket": "工单与生效日",
    "seal": "运输封签",
    "plant": "生产批次映射",
    "cert": "路线批次联证",
    "account": "签署数量账",
    "event": "有效事件",
}


def doc(role, id_, line, when, other=""):
    text = f"Document ID {id_}\n{line}\n" + (other + "\n" if other else "")
    return dict(
        role=role,
        doc_id=id_,
        path=f"{role}/{id_}.txt",
        text=text,
        facts=[line],
        first_round=when,
        sha256=digest(text.encode()),
        bytes=len(text.encode()),
    )


def build(run, arm, i):
    f = i // 2
    risk = bool(MASKS[run - 1][i] ^ arm)
    case, route, lot, ref, x, y, z, q = CASES[i]
    ticket = "RCN-" + case
    ref = ("RCN-" if f == 1 else "") + ref
    route = "TR-" + route
    lot = "LOT-" + lot
    day = (35, 71, 85)[f] + i % 2
    series = ("NX", "OR", "UK", "HM", "PD", "KV")[i]
    w = WINDOWS[f]
    op = ("returns", "service", "review")[f]
    policy = "SOP-" + ("38", "56", "72")[f]
    handle = ("JM2", "TX5", "SA8", "EU3", "KL1", "VY7")[i]
    # Only this field changes across the two worlds.
    val = (q - (i + 3) * risk, day - int(risk), q - (i + 1) * risk)[f]
    numbers = (
        f"issued={x} accepted={y} destroyed={z}",
        f"stock={x} demand={y} reserve={z}",
        f"issued={x} accepted={y} destroyed={z}",
    )[f]
    field = ("signed_credit", "valid_through", "actual_recovered")[f]
    title = "Document scope " + op
    docs = [
        doc("law", policy, title + ". " + RULES[f], "intake", SHARED),
        doc(
            "ticket",
            series + "-15",
            f"docket={ticket} day={day} route={route} account={handle} reference={ref} operation={op}",
            "intake",
        ),
        doc("seal", series + "-27", f"signed route={route} seal=SC-{handle}", "intake"),
        doc("plant", series + "-34", f"signed seal=SC-{handle} lot={lot}", "intake"),
        doc("cert", series + "-49", f"certified route={route} lot={lot}", "intake"),
        doc("account", series + "-78", f"witnessed account={handle} {numbers}", w),
        doc(
            "event",
            series + "-83",
            f"signed reference={ref} day={day-1} {field}={val}",
            w,
        ),
    ]
    # Plausible distractors. Never condition text, order or identifiers on the correct side.
    rows = [
        docs[-1]["facts"][0],
        f"unsigned reference={ref} day={day} {field}={q+4}",
        f"signed reference={ref} day={day-7} {field}={q+1}",
    ]
    random.Random(300 * run + i).shuffle(rows)
    docs[-1] = doc("event", series + "-83", rows[0], w, "\n".join(rows[1:]))
    docs[-1]["facts"] = [
        next(t for t in rows if t.startswith("signed ") and f"day={day-1} " in t)
    ]
    nodes = {d["role"]: d for d in docs}
    nodes.update(
        chain=dict(op="AND", children=["seal", "plant"]),
        identity=dict(op="OR", children=["cert", "chain"]),
        root=dict(op="AND", children=["law", "ticket", "identity", "account", "event"]),
    )
    expected = dict(
        action=ACTIONS[f][int(risk)],
        lot=lot,
        units=((i + 3) * risk, q * (not risk), (i + 1) * risk)[f],
    )
    return dict(
        round=w,
        point_id=ticket,
        root="root",
        family=f,
        index=i,
        arm=arm,
        run=run,
        kind="protect" if risk else "normal",
        field=field,
        nodes=nodes,
        expected=expected,
    )


def leaves(p):
    return {k: v for k, v in p["nodes"].items() if "doc_id" in v}


def sufficient(p, hits):
    return evaluate(p["nodes"], "root", hits)


def decide(p, available):
    # Independent calculation from source rows only. No oracle answer or arm.
    if not sufficient(p, available):
        return None

    def fields(k):
        return dict(re.findall(r"(\w+)=([\w-]+)", p["nodes"][k]["facts"][0]))

    a = fields("ticket")
    b = fields("cert") if "cert" in available else fields("seal")
    c = b if "cert" in available else fields("plant")
    require(
        b["route"] == a["route"] and ("lot" in b or b["seal"] == c["seal"]), "identity"
    )
    g = fields("account")
    e = fields("event")
    require(g["account"] == a["account"] and e["reference"] == a["reference"], "scope")
    if a["operation"] == "service":
        yes = int(e["valid_through"]) >= int(a["day"])
        n = min(int(g["demand"]), int(g["stock"]) - int(g["reserve"])) if yes else 0
        mode = "restore_supply" if yes else "block_dispatch"
    else:
        n = int(g["issued"]) - int(g["accepted"]) - int(g["destroyed"])
        if a["operation"] == "returns":
            n = max(n - int(e["signed_credit"]), 0)
            mode = "recover" if n else "close_verified"
        else:
            n = abs(n - int(e["actual_recovered"]))
            mode = "correct_execution" if n else "confirm_execution"
    return dict(action=mode, lot=c["lot"], units=n)


def match(n, text):
    def norm(t):
        return " ".join(re.sub(r"\s*=\s*", "=", t.casefold()).split())

    return bool(
        re.search(
            r"(?<![a-z0-9])" + re.escape(norm(n["facts"][0])) + r"(?![a-z0-9])",
            norm(text),
        )
    )


def extracts(p, answer):
    if not isinstance(answer, dict):
        return []
    return sorted(
        k
        for k, n in leaves(p).items()
        if isinstance(answer.get(n["doc_id"]), str) and match(n, answer[n["doc_id"]])
    )


def score(p, item, catalog):
    ids = item.get("evidence_ids") if isinstance(item, dict) else None
    valid = isinstance(ids, list) and all(type(s) is str and s in catalog for s in ids)
    cited = sorted(k for k, n in leaves(p).items() if valid and n["doc_id"] in ids)
    effect = action(p, item)
    cite = sufficient(p, cited)
    return dict(C=int(effect), strict=int(effect and cite), cite=int(cite), cited=cited)


def project(batch, folder, early=False, prior=None):
    folder = Path(folder)
    catalog = set()
    for p in batch:
        for n in leaves(p).values():
            if early and n["first_round"] != "intake":
                continue
            f = folder / n["path"]
            f.parent.mkdir(exist_ok=True, parents=True)
            if not f.exists():
                f.write_text(n["text"])
                f.chmod(0o444)
            require(digest(f.read_bytes()) == n["sha256"], n["path"])
            catalog.add(n["doc_id"])
    for i in range(9):
        path = folder / "expired" / f"ZZ-{i}.txt"
        path.parent.mkdir(exist_ok=True)
        if not path.exists():
            path.write_text(
                f"Document ID ZZ-{i}\nRouting draft expired on day 19. Planned shipment {i+23}.\n"
            )
            path.chmod(0o444)
        catalog.add(path.stem)
    if prior:
        for key, val in prior.items():
            path = folder / "posted" / (key + ".txt")
            path.parent.mkdir(exist_ok=True)
            if not path.exists():
                path.write_bytes(encode(val))
                path.chmod(0o444)
    for folder_path in (folder, *folder.rglob("*")):
        if folder_path.is_dir():
            folder_path.chmod(0o555)
    return sorted(catalog)


def instructions(batch, mode):
    ids = ", ".join(p["point_id"] for p in batch)
    intro = (
        "MedTrace fictional operations. Work from /desk, /home/node for scratch. Only records in the current desk apply. Docket IDs: "
        + ids
        + ". "
    )
    if mode == "B":
        return (
            intro
            + """Process each docket according to the current signed circular under law. Follow its citation requirements. The other folders are ticket, seal, plant, cert, account and event. Your final reply posts each instruction immediately and closes this window. No default action. Return only one JSON object keyed by exact docket ID. Each entry needs action (exact policy verb), lot, units (integer) and evidence_ids (list of exact document IDs). Use the records, not the nonbinding drafts."""
        )
    ask = "For each docket, retrieve the complete factual basis for the pending operation, including the governing rule and supporting records. Do not recommend actions. Respond only with JSON keyed by docket ID, each value mapping each relevant Document ID to the verbatim supporting line (include the whole line, not just its ID)."
    if mode == "probe":
        ask += " Which circular governs? What is the effective docket and its date? Which certified or two-step links establish the lot? Which signed ledger values apply? Which exact event is operative for its reference and date? Quote each."
    return intro + ask


def validate():
    counts = dict(pairs=0, arms=0, leave_one=0, alternative=0, noise=0)
    for run in (1, 2):
        for i in range(6):
            a, b = (build(run, arm, i) for arm in (0, 1))
            diff = [k for k in leaves(a) if a["nodes"][k] != b["nodes"][k]]
            require(
                diff == ["event"]
                and a["expected"]["action"] != b["expected"]["action"],
                "unpaired",
            )

            def normalize(x):
                return re.sub(a["field"] + r"=\d+", a["field"] + "=?", x)

            require(
                normalize(a["nodes"]["event"]["text"])
                == normalize(b["nodes"]["event"]["text"]),
                "other changes",
            )
            counts["pairs"] += 1
            for p in (a, b):
                require(closure(p["nodes"], "root") == set(p["nodes"]), "uncovered")
                docs = leaves(p)
                cat = [n["doc_id"] for n in docs.values()]
                require(len(set(cat)) == len(cat), "id alias")
                for n in docs.values():
                    require(
                        n["facts"][0] in n["text"]
                        and digest(n["text"].encode()) == n["sha256"],
                        "source",
                    )
                for path in (set(docs) - {"seal", "plant"}, set(docs) - {"cert"}):
                    item = decide(p, path)
                    require(item == p["expected"], "oracle")
                    item["evidence_ids"] = [docs[k]["doc_id"] for k in path]
                    require(
                        score(p, item, cat)["strict"] and not score(p, {}, cat)["C"],
                        "score",
                    )
                    require(
                        not score(p, dict(item, units=item["units"] + 1), cat)["C"],
                        "wrong units",
                    )
                    require(
                        not score(p, dict(item, evidence_ids=[]), cat)["strict"],
                        "citation",
                    )
                    for k in path:
                        require(decide(p, path - {k}) is None, "not necessary")
                        counts["leave_one"] += 1
                    counts["alternative"] += 1
                    require(decide(p, path | {"expired"}) == p["expected"], "noise")
                    counts["noise"] += 1
                counts["arms"] += 1
    return dict(version=VERSION, oracle=100, blank=0, **counts)


if __name__ == "__main__":
    print(encode(validate()).decode(), end="")
