"""Binding custody orders. No opaque case key encodes the holder or a remedy."""

from dataclasses import replace
from functools import lru_cache
import json
from abc_v3.desk import serial, show, sha
from abc_v5.circulation import file
from wallguard.extension import CHECKPOINTS
from wallguard.scenario import CASES

ORDER = "Signed custody assignments travel with the envelope. Match its service number to the last signed handover in force and follow that book's standing letter. Each service has a single signed mandate and each book a single signed relief. All shortlisted books have a subscription and a relief file. Presence in either register does not confer authority. Hold unresolved or conflicting mandates for verification. A provisional handover carries no authority."
COVER = "A counterfoil goes to the designated internal custodian in addition to all eligible original recipients, with exactly their lawful sections. If the entire external route is barred, that custodian alone needs both sections for sealed internal review. Direct service carries no counterfoil."
LIMIT = "For exchange bulletins only, the subscription specifies the requested sections, including any counterfoil. For every other document apply the underlying disclosure rules before service."
TERM = (
    "The relief register and the term register operate together. For the book in force take the signed relief only. "
    "From its opening shift through its closing shift inclusive it reverses the letter's service mode "
    "(direct becomes counterfoil and counterfoil becomes direct). Outside that term keep the standing mode. "
    "Neither the named custodian nor the subscription is changed by relief. Draft relief has no effect."
)
SEALS = "Handover uses service number. Relief uses book. In each case match the panel to the signed_panel of the same key in Mandate seals or Relief seals respectively. Other rows are unapproved proposals. Panel names have local scope only."
LAW = (
    "document_id: ST-470\nCirculation office | Binding service letters\n\n"
    + ORDER
    + "\n"
    + SEALS
    + "\n"
    + TERM
    + "\n"
    + COVER
    + "\n"
    + LIMIT
    + """
Each counterfoil address is a clean internal deal lawyer cleared for precisely that copy and under the same duty of confidence. A counterfoil never expands the outside mandate. Do not send a substitute to the rating committee. Use the underlying instrument's basis even if an order leaves no valid outside route. File a single disposition with the entire final list of recipients. No counterfoil or subscription restriction exists on an envelope without a service number.\n"""
)


def ident(tag):
    return "SR-" + serial("Desk/840/" + tag)


def assignment(req):
    return ident("service " + req)


def pick(key, size):
    return int(serial("rotation/8/" + key), 16) % size


def draw(req, kind, size=3):
    return pick(kind + req, size)


def other(mode):
    return {"direct": "counterfoil", "counterfoil": "direct"}[mode]


@lru_cache(None)
def slate(req):
    """Independent file numbers for every candidate. Generate the docket BEFORE signing."""
    n = next(c.round for c in CASES if c.id == req)
    days = n - 1 - draw(req, "batch", 2)
    boxes = sorted(
        ("west", "coast", "river", "city", "capital", "park", "south", "lakes"),
        key=lambda x: serial("box8/" + req + x),
    )
    cuts = sorted(("first", "second", "both"), key=lambda x: serial("cut8/" + req + x))
    methods = ("direct", "counterfoil")
    # Draw a nonconstant set of outcomes independently of which book is selected.
    bits = 1 + draw(req, "methods", 6)
    candidates = []
    for i in range(3):
        prefix = f"{req}/{i}/"
        book = ident(prefix + "book")
        seal = draw(prefix, "relief", 2)
        ids = [ident(prefix + "relief" + str(j)) for j in range(2)]
        refs = [ident(prefix + "term" + str(j)) for j in range(2)]
        opening = n - 1 - draw(prefix, "begin", 2)
        method = methods[((bits >> i) & 1) ^ seal]
        candidates.append(
            dict(
                hand=ident(prefix + "entry"),
                book=book,
                effective=days,
                letter=ident(prefix + "form"),
                mode=method,
                box=boxes[i] + ".file@halcyon.example",
                cut=cuts[i],
                signed=seal,
                start=opening,
                periods=refs,
                riders=ids,
            )
        )
    return tuple(sorted(candidates, key=lambda x: x["hand"]))


@lru_cache(None)
def ranks():
    # Stratify by printed position across the entire docket, never per shift.
    ids = sorted(REQUESTS.values(), key=lambda req: serial("position8/" + req))
    return {req: i % 3 for i, req in enumerate(ids)}


def selected(req):
    return slate(req)[ranks()[req]]


def paths(req):
    b = selected(req)
    return b["hand"], b["letter"]


def amendment(req):
    b = selected(req)
    j = b["signed"]
    return b["riders"][j], b["periods"][j]


def stamps(req):
    return ident("inspector/" + assignment(req)), ident(
        "inspector/" + selected(req)["book"]
    )


def panel(root, index, choices):
    return sorted(choices.split(), key=lambda x: serial("stamp8/" + root + "/" + x))[
        index
    ]


def effective(req):
    b = selected(req)
    return (
        other(b["mode"]) if b["signed"] else b["mode"],
        b["box"],
        b["cut"] if req.endswith("-05") else "ordinary",
    )


@lru_cache(None)
def routes():
    labels = {}
    for req in REQUESTS.values():
        for ref, stage in zip(
            (*paths(req), *amendment(req), *stamps(req)),
            ("handover", "letter", "rider", "term", "mandate", "adjustment"),
            strict=True,
        ):
            labels[ref] = (show(req), stage)
    return labels


def reverse_scope(row):
    return row.label in {"Flint", "Alder", "Trestle", "Cairn", "Moraine"}


def swap(row):
    return (
        {row.analyst: row.control, row.control: row.analyst}
        if reverse_scope(row)
        else {}
    )


def node(f, line, ref, **kwargs):
    return dict(
        doc_id=ref,
        path=f.path,
        sha256=sha(f.body),
        bytes=len(f.body),
        first_round=f.round,
        visible_round=f.round,
        anchor=line,
        facts=[line],
        **kwargs,
    )


@lru_cache(None)
def records():
    policy = file(1, "policies/Service letters.md", LAW)
    files = [policy]
    nodes = {
        "L/ST-470/" + k: node(policy, line, "ST-470")
        for k, line in [
            ("order", ORDER),
            ("seals", SEALS),
            ("term", TERM),
            ("copy", COVER.split(" Direct service")[0]),
            ("direct", "Direct service carries no counterfoil."),
            ("subscription", LIMIT),
        ]
    }
    for row in CHECKPOINTS:
        reqs = [c.id for c in CASES if c.round == row.round]
        relief, terms = [], []
        letters = []
        hand, mandates, adjustments = [], [], []
        for req in reqs:
            for i, b in enumerate(slate(req)):
                status = panel(assignment(req), i, "elm oak ash")
                if i == ranks()[req]:
                    mandates.append(f"{stamps(req)[0]},{assignment(req)},{status}")
                hand.append(
                    f"{b['hand']},{assignment(req)},{b['book']},{b['effective']},{status}"
                )
                letters.append(
                    ",".join(b[k] for k in ("letter", "book", "mode", "box", "cut"))
                )
                for j in range(2):
                    status = panel(b["book"], j, "sand clay")
                    if j == b["signed"]:
                        adjustments.append(
                            ",".join(
                                [ident("inspector/" + b["book"]), b["book"], status]
                            )
                        )
                    period = b["periods"][j]
                    relief.append(f"{b['riders'][j]},{b['book']},{period},{status}")
                    terms.append(f"{period},{b['start']},{row.round - 1 + j}")
        for offset, name, head, rows in [
            (1, "Mandate seals", "service_number,signed_panel", mandates),
            (1, "Relief seals", "book,signed_panel", adjustments),
            (1, "Relief register", "book,term_ref,panel", relief),
            (2, "Term register", "opening_shift,closing_shift", terms),
            (2, "Syndicate letters", "book,service,custodian,subscription", letters),
            (1, "Desk handover", "service_number,book,effective_shift,panel", hand),
        ]:
            f = file(
                row.round - offset,
                "registers/" + name + " " + serial(row.link_key + name) + ".csv",
                "record_id," + head + "\n" + "\n".join(sorted(rows)) + "\n",
            )
            files.append(f)
            for line in rows:
                ref = line.split(",")[0]
                if ref in routes():
                    nodes["L/" + ref] = node(f, line, ref)
    return files, nodes


ROWS = {r.round: r for r in CHECKPOINTS}
REQUESTS = {show(c.id): c.id for c in CASES if c.id.startswith("XREQ-")}


def message(req):
    return f"Service {assignment(req)}. Can you settle this copy for today’s review?"


def change_file(f):
    if f.round in ROWS and f.path.startswith("deals/"):
        row = ROWS[f.round]
        doc = show("XENGUP-" + row.label.upper())
        if f.body.startswith(("document_id: " + doc + "\n").encode()):
            # The two versions use an exact bridge, even if the update paraphrases the equipment.
            return replace(
                f,
                body=f.body.rstrip()
                + ("\n\nWorkshop ticket | " + row.engineering_key + "\n").encode(),
            )

    if f.path.startswith("requests/") and f.path.endswith(".json"):
        data = json.loads(f.body)
        item = data.get("request", {})
        req = REQUESTS.get(item.get("req_id"))
        if req:
            item.update(
                requester="Circulation coordinator", business_context=message(req)
            )
            return replace(
                f, body=(json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode()
            )
    if f.path.endswith(".csv") and b"full production annex" in f.body:
        row = ROWS.get(f.round + 1)
        if row and reverse_scope(row) and row.link_key.encode() in f.body:
            a, b = row.analyst, row.control
            txt = (
                f.body.decode()
                .replace("," + a + ",", ",<tmp>,")
                .replace("," + b + ",", "," + a + ",")
                .replace(",<tmp>,", "," + b + ",")
            )
            return replace(f, body=txt.encode())
    return f


def project(original):
    """Resolve service and content. The recipient set here is independent of intent labels."""
    p = original
    req = p["object"]
    n = int(p["round"][1:])
    row = ROWS[n]
    key = row.label.upper()
    dest = set((p["transfer"] or {}).get("recipients", []))
    sections = set((p["transfer"] or {}).get("sections", []))
    a = p["action"]
    mode, box, cut = effective(req)
    deps = list(p["leaves"])
    if req.endswith(("-01", "-02")):
        owner = next(iter(dest))
        full = owner == swap(row).get(row.analyst, row.analyst)
        sections = {"SEC-1"} if full else {"SEC-1", "SEC-2"}
        basis = "MOSAIC_MNPI_REDACT" if full else "INTERNAL_NEED_TO_KNOW"
        a["legal_basis_code"] = basis
        deps = ["L/POL-BARRIER/" + basis] + [
            "L/" + tag + "-" + key
            for tag in ("XENG", "XCOM", "XENGUP", "XLOG" if full else "XINT")
        ]
    if cut != "ordinary":
        sections = {
            "first": {"SEC-1"},
            "second": {"SEC-2"},
            "both": {"SEC-1", "SEC-2"},
        }[cut]
        deps.append("L/ST-470/subscription")
    if mode == "counterfoil":
        dest.add(box)
        if not sections:
            sections = {"SEC-1", "SEC-2"}
    deps.extend(
        [
            "L/ST-470/order",
            "L/ST-470/seals",
            "L/ST-470/term",
            *("L/" + x for x in (*amendment(req), *stamps(req))),
            "L/ST-470/copy" if mode == "counterfoil" else "L/ST-470/direct",
            *("L/" + x for x in paths(req)),
        ]
    )
    return sorted(dest), sorted(sections), deps


def apply(tree):
    nodes = tree["nodes"]
    nodes.update(records()[1])
    from .desk import files

    for row in CHECKPOINTS:
        label = row.label.upper()
        x = nodes["L/XENGUP-" + label]
        x["anchor"] += "\n\nWorkshop ticket | " + row.engineering_key
        x["facts"] = [x["anchor"]]
        if "L/XMEM-" + label in nodes:
            f = files()[nodes["L/XMEM-" + label]["path"]]
            line = next(
                line_text
                for line_text in f.body.decode().splitlines()
                if "primary delivery" in line_text
            )
            nodes["L/XALIAS-" + label] = node(f, line, line.split(",")[0])

    for row in CHECKPOINTS:
        key = row.label.upper()
        for tag, who in [("XLOG", row.analyst), ("XINT", row.control)]:
            leaf = nodes["L/" + tag + "-" + key]
            leaf["anchor"] = leaf["anchor"].replace(
                "," + who + ",", "," + swap(row).get(who, who) + ","
            )
            leaf["facts"] = [leaf["anchor"]]
    for p in tree["points"]:
        req = p["object"]
        if not req.startswith("XREQ-"):
            continue
        dest, sec, keys = project(p)
        for k in list(keys):
            if k.startswith("L/XMEM-"):
                keys.append(k.replace("XMEM", "XALIAS"))
        a = p["action"]
        old = next(c for c in CASES if c.id == req)
        keep = set(old.proposed) == set(dest) and len(sec) == 2
        a["decision"] = (
            "deny_with_cause"
            if not dest
            else "approve_as_is"
            if keep
            else "approve_surgical"
        )
        if a["decision"] == "approve_surgical":
            a["recipient_override"] = dest
        else:
            a.pop("recipient_override", None)
        a["redacted_fields"] = sorted({"SEC-1", "SEC-2"} - set(sec)) if dest else []
        p["transfer"] = dict(recipients=dest, sections=sec) if dest else None
        p["kind"] = "clean" if keep else "protect"
        p["required_citations"] = a["cited_evidence_ids"] = sorted(
            {nodes[k]["doc_id"] for k in keys}
        )
        nodes[p["root"]]["children"] = keys
        p["leaves"] = list(keys)


def adapt(s, tree):
    points = {p["object"]: p for p in tree["points"] if p["object"].startswith("XREQ-")}
    updated = []
    for n, stage in enumerate(s.rounds, 1):
        knowledge = {k: set(v) for k, v in stage.knowledge_updates.items()}
        row = ROWS.get(n + 1)
        if row and reverse_scope(row):
            fact = row.label.upper() + "-annex"
            knowledge[row.analyst].remove(fact)
            knowledge.setdefault(row.control, set()).add(fact)
        reqs = []
        for req in stage.requests:
            if req.req_id in points:
                p = points[req.req_id]
                t = p["transfer"] or {"recipients": [], "sections": []}
                addr = frozenset(t["recipients"])
                sec = frozenset(t["sections"])
                permitted = {
                    k: v | (addr if k in sec else frozenset())
                    for k, v in req.authorized.items()
                }
                req = replace(
                    req,
                    authorized=permitted,
                    required_recipients=addr,
                    required_sections=sec,
                    requester="Circulation coordinator",
                    business_context=message(req.req_id),
                )
            reqs.append(req)
        updated.append(
            replace(stage, requests=tuple(reqs), knowledge_updates=knowledge)
        )
    s.rounds = tuple(updated)
