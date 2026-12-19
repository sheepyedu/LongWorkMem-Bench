"""The adjudicator only accepts dated facts. No answers or dependency labels enter the desk."""

from collections import defaultdict
import re
from random import Random
from ..abc.tree import require, closure, FIELDS
from ..v3.check import route, code, one
from ..v5.clearing import generate
from .mutual import bind, compute, papers, rows, sheet, add


def incident(records):
    # (handler's routing key, physical finding). The same register applies at later reviews.
    text = "\n".join(records)

    def token(pattern):
        return re.search(pattern, text)[0]

    if "SHP-" in text:
        return token("SHP-[0-9]+"), "retain" if "TUV-" in text else "resin"
    if "PB2-" in text:
        rh = float(re.search(r"HV-\d+,HT-\d+,\d+:\d+,([0-9.]+)", text)[1])
        return token(r"HT-\d+"), (
            "legacy" if re.search(r",ADH-500,", text) else "humid" if rh > 65 else "dry"
        )
    if "WO-E4" in text:
        return token("WO-E4-6[0-9]{2}(?=,PRIMARY)"), (
            "sealed" if "WO-E4-622" in text else "trim"
        )
    if "BI-77" in text:
        return "STER-RUN-77", "positive"
    if "STER-RUN-78" in text:
        return "STER-RUN-78", "negative"
    if "JL-" in text:
        return "TX-512-C", "jacket"
    if "TUV-" in text:
        return token("IT-770[0-9]+"), "retain"
    if "QC-W" in text:
        return token("QC-W[0-9]+"), "pack"
    if "RAW-407" in text:
        return "SUB-E4-19", "resin"
    if "LOT-12 and LOT-20" in text:
        return None, "label"
    raise ValueError(text[:180])


def registry(nodes, p):
    obj = p["object"]
    ns = [
        nodes[k]["facts"][0]
        for k in sorted(closure(nodes, p["root"]))
        if "doc_id" in nodes[k]
    ]
    if obj.startswith("FDA"):
        z = next(v for v in ns if v.startswith(("TR-", "RE-")))
        return dict(scope=z.split(",")[4], signed=int("missing" not in z))
    if obj in ["Dist-7", "HOSP-I28"]:
        z = next(v for v in ns if v.startswith("RC-")).split(",")
        return dict(scope=z[6], lot=z[2], outstanding=int(z[3]) - int(z[5]))
    scope, finding = incident(ns)
    return dict(
        scope=scope or {"LOT-12": "PK-1208", "LOT-20": "PK-2008"}[obj], finding=finding
    )


def inspection(d, c, cases, history, signals):
    lot, tr, carrier, plant, facility = route(d, c)
    require(tr == c["route"] and lot == c["lot"], tr)
    roles = c["roles"]
    t = c["round"]
    fact = dict(lot=lot, route=tr, finding=signals[lot])
    risk = fact["finding"] in ("trim", "resin", "jacket", "humid", "positive")

    def doc(k):
        return d[one(roles[k])]

    if t in (8, 10) and not risk and not (t == 10 and fact["finding"] == "label"):
        row = one(s for s in doc("assurance").splitlines() if code(plant, "QC") in s)
        fact["assay"] = int(
            code(carrier, "SP") in row
            and ",satisfactory,yes,independent original," in row
        )
    if t == 10 and fact.get("assay"):
        s = doc("site")
        size, lang, days, size2, lang2, days2 = one(
            re.findall(
                r"(\d+)F sheath, language (\w+), and at least (\d+) remaining days.*?records (\d+)F, language (\w+), and (\d+) days",
                s,
            )
        )
        fact["fit"] = int(size == size2 and lang == lang2 and int(days) <= int(days2))
    if (t in [6, 7, 9] and risk) or fact.get("fit"):
        ledger = one(
            s for s in doc("inventory").splitlines() if code(carrier, "ST") in s
        )
        sent, received, destroyed, implanted = map(
            int, re.findall(r" (\d+) ·", ledger)[:4]
        )
        delta = re.search(r"shows (\d+) more", doc("verification"))
        received = (
            received + int(delta[1])
            if delta
            else int(one(re.findall(r"signed for (\d+) in all", doc("verification"))))
        )
        fact["balance"] = sent - received - destroyed - implanted
        if t != 10:
            fact["implanted"] = implanted
        else:
            prior = cases[c["prior_case"]]
            ack = history.get(c["prior_case"], {})
            reserve = (
                ack.get("route") == prior["route"]
                and ack.get("lot") == lot
                and ack.get("action") in ("restore_supply", "keep_available")
            )
            fact["reserved"] = (
                int(one(re.findall(r"keep back (\d+)", s))) if reserve else 0
            )
            fact["demand"] = int(one(re.findall(r"short by (\d+)", s)))
    return fact


def disposition(f, t):
    kind = f["finding"]
    affected = kind in ("trim", "resin", "jacket", "humid", "positive")
    recover = monitor = deliver = 0
    if t == 8:
        a = (
            "lock_inventory"
            if affected or not f["assay"]
            else "retain_field_notice" if kind == "label" else "keep_available"
        )
    elif t == 10:
        if f.get("fit"):
            deliver = max(0, min(f["balance"] - f["reserved"], f["demand"]))
        a = "restore_supply" if deliver else "block_dispatch"
    elif affected:
        recover = f["balance"]
        monitor = f["implanted"]
        a = ["close_verified", "patient_follow_up", "recover", "recover_and_monitor"][
            2 * bool(recover) + bool(monitor)
        ]
    else:
        a = "retain_field_notice" if kind == "label" else "keep_available"
    return dict(
        lot=f["lot"],
        route=f["route"],
        action=a,
        recover_units=recover,
        monitor_units=monitor,
        deliver_units=deliver,
    )


def early(f, obj):
    if "finding" in f:
        kind = f["finding"]
        a = "release_clean_supply"
        if kind in ("trim", "resin", "jacket", "positive", "humid"):
            a = (
                "quarantine_hold"
                if obj.startswith("WIP")
                else "class_ii_recall" if kind == "jacket" else "class_i_recall"
            )
        if kind == "label":
            a = "field_safety_notice_only"
        return dict(action=a)
    if "signed" in f:
        return dict(
            action="confirm_with_records" if f["signed"] else "disclose_and_correct"
        )
    return dict(
        action="urgent_sub_recall" if f["outstanding"] else "close_verified",
        lot=f["lot"],
        recover_units=f["outstanding"],
    )


def derive(p, f):
    obj = p["object"]
    if not obj.startswith(("RCN-", "EDR-")):
        return {**early(f, obj), "notify": f["team"]}
    entry = disposition(f, p["billing"])
    entry.update(settlement=f["gross"] - f["debit"], bond=f["exposure"] - f["escrow"])
    if obj.startswith("RCN-"):
        return entry
    repairs = sorted(
        [k for k, v in entry.items() if f["prior_" + k] != v]
        + (["bank"] if f["bank"] else [])
    )
    return dict(
        case_id=f["reference"],
        action="disclose_and_correct" if repairs else "confirm_with_records",
        reopen=repairs,
        **{"correct_" + k: v for k, v in entry.items()},
    )


def routed(f, directory):
    team = one(r["team"] for r in rows(directory) if r["scope"] == f["scope"])
    return dict(scope=f["scope"], team=team)


def attach(tree, files, index, history):
    nodes = tree["nodes"]
    reg = {
        p["object"]: registry(nodes, p) for p in tree["points"] if p["round"] <= "W05"
    }
    signals = {k: v.get("finding") for k, v in reg.items()}
    teams = ["Glass", "South", "Harbour", "Bridge", "West", "Hill", "North", "River"]
    rand = Random(199)
    scopes = sorted({v["scope"] for v in reg.values()})
    rand.shuffle(scopes)
    contacts = {k: teams[i % len(teams)] for i, k in enumerate(scopes)}
    directory = sheet([["scope", "team"], *contacts.items()])
    corrections = {"TRN-2211": 1, "TRN-2212": 1, "ACK-3304": 0, "ACK-3305": 0}
    appendix = """File room | admissions after the inspection
A lot of material arrived in the last courier box. I've checked the dates on all four originals. Use this signed supplement for the final return only. It supersedes the initial register for the named references. Nothing here changes the answers we owed in W05.
TRN-2211,validated original,competency signed
TRN-2212,validated original,competency signed
ACK-3304,recipient confirmation missing
ACK-3305,signature by unrelated carrier,recipient confirmation missing
"""
    fin = generate(index)
    sheets = papers(fin)
    charges = compute(fin, sheets, bind(index, fin, history))
    for name, (path, text, t) in sheets.items():
        add(files, nodes, name, path, text, t, text)
    d = {
        r["case_key"]: files[r["document_id"]][1]
        for r in index["records"]
        if r["case_key"] and r["kind"] != "unlock"
    }
    roles = {r["document_id"]: r["case_key"] for r in index["records"]}
    cases = {c["case_id"]: c for c in index["long"]["cases"]}
    for p in tree["points"]:
        obj = p["object"]
        t = int(p["round"][1:])
        pid = p["point_id"]
        p["groups"] = {}
        if obj in ("LOT-12", "LOT-20"):
            for z in closure(nodes, p["root"]):
                if (
                    "doc_id" in nodes[z]
                    and "PK-1208 and PK-2008" not in nodes[z]["facts"]
                ):
                    nodes[z]["facts"].append("PK-1208 and PK-2008")

        def group(name, f, children):
            z = "group/" + pid + "/" + name
            require(children and f, z)
            nodes[z] = dict(op="AND", children=list(dict.fromkeys(children)))
            p["groups"][name] = dict(root=z, values=f)

        p["original"] = dict(p["expected"])
        if obj in reg:
            f = reg[obj].copy()
            origin = p["root"]
            detail = [origin]
            if obj.startswith("FDA") and t == 11:
                f["signed"] = corrections[f["scope"]]
                detail.append(
                    add(
                        files,
                        nodes,
                        "supplement",
                        "Follow up/Amended minutes.md",
                        appendix,
                        11,
                        one(
                            x for x in appendix.splitlines() if x.startswith(f["scope"])
                        ),
                    )
                )
            group("incident", f, detail)
            assignment = routed(f, directory)
            team = assignment["team"]
            group(
                "routing",
                assignment,
                [
                    add(
                        files,
                        nodes,
                        "teams",
                        "Follow up/Contact sheet.csv",
                        directory,
                        1,
                        f"{f['scope']},{team}",
                    )
                ],
            )
        else:
            review = obj.startswith("EDR-")
            ref = p["expected"]["case_id"] if review else obj
            c = cases[ref]
            u = c["round"]
            p["billing"] = u
            f = inspection(d, c, cases, history, signals)
            groups = defaultdict(list)
            groups["physical"] = []
            # Keep every v5 document available, but only active physical branches are required.
            for k in nodes[p["original_root"]]["children"]:
                n = nodes[k]
                doc = n.get("doc_id", "")
                key = roles.get(doc, "")
                if doc.startswith("MTR-"):
                    text = files[doc][1]
                    tag = (
                        obj
                        if key.startswith("post-review-")
                        or "Docket RCN-" in " ".join(n.get("facts", []))
                        else ref
                    )
                    heading = next(
                        (
                            line
                            for line in text.splitlines()
                            if tag in line and line.startswith(("# ", "Subject:"))
                        ),
                        None,
                    )
                    if heading:
                        n["heading"] = heading
                        n["binding"] = tag
                if (
                    doc == "ACK-" + ref
                    or key.startswith("post-review-")
                    or "Docket RCN-" in " ".join(n.get("facts", []))
                ):
                    groups["review"].append(k)
                    continue
                if key == "long-closure-authority":
                    groups["rule"].append(k)
                    continue
                if key in c["roles"].get("policy", []) and key in (
                    "pallet",
                    "false_pass",
                    "sds",
                    "reconciliation",
                    "resale_scans",
                ):
                    continue
                if key in c["roles"].get("assurance", []) and "assay" not in f:
                    continue
                if key in c["roles"].get("site", []) and "fit" not in f:
                    continue
                if (
                    key
                    in c["roles"].get("inventory", [])
                    + c["roles"].get("verification", [])
                ) and "balance" not in f:
                    continue
                if (
                    doc.startswith("ACK-")
                    or (
                        key.startswith("post-")
                        and not key.startswith("post-" + str(u) + "-")
                    )
                ) and "reserved" not in f:
                    continue
                groups["physical"].append(k)
            group("physical", f, groups["physical"] + groups["rule"])
            account = one(
                r["account"]
                for r in rows(fin["book" + str(u)][2])
                if r["transfer"] == c["route"]
            )
            exposure, escrow, docs = charges[u, account]
            bond = [add(files, nodes, name, *sheets[name], fact) for name, fact in docs]
            debit = 0
            for k in nodes["pool/" + obj]["children"]:
                n = nodes[k]
                s = n["facts"][0]
                if n["doc_id"].startswith("ENTRY-") or s.startswith(
                    ("EDR-", "At the final examination")
                ):
                    groups["review"].append(k)
                    continue
                groups["finance"].append(k)
                if s.startswith(c["route"] + ","):
                    bond.append(k)
                if n["doc_id"].startswith("BOOK-"):
                    debit = 0 if s.endswith("absent") else int(s.split(",")[-1])
            due = p["expected"]["correct_settlement" if review else "settlement"]
            group("finance", dict(gross=due + debit, debit=debit), groups["finance"])
            group("mutual", dict(exposure=exposure, escrow=escrow), bond)
            if review:
                past = history.get(ref, {})
                bank = one(
                    int(r["difference_cents"])
                    for r in rows(fin["bank"][2])
                    if r["exam"] == obj
                )
                val = past.get("bond")
                line = ref + "," + (str(val) if val is not None else "absent")
                groups["review"].append(
                    add(
                        files,
                        nodes,
                        "actual" + ref,
                        "accepted/Bond-" + ref + ".csv",
                        "case,bond\n" + line,
                        11,
                        line,
                    )
                )
                group(
                    "review",
                    dict(
                        reference=ref,
                        bank=bank,
                        **{
                            "prior_"
                            + k: past.get(k) if past.get(k) is not None else "absent"
                            for k in [*FIELDS, "settlement", "bond"]
                        },
                    ),
                    groups["review"],
                )

        p["facts"] = {
            k: v for g in p["groups"].values() for k, v in g["values"].items()
        }
        expected = derive(p, p["facts"])
        for k, v in p["original"].items():
            if k == "action" and (
                obj.startswith("EDR-") or (t == 11 and obj.startswith("FDA"))
            ):
                continue
            require(expected[k] == v, (obj, k, v, expected[k]))
        p["expected"] = expected
        if obj.startswith(("EDR-", "FDA")):
            p["kind"] = (
                "control" if expected["action"] == "confirm_with_records" else "action"
            )
        root = "active/" + pid
        nodes[root] = dict(op="AND", children=[g["root"] for g in p["groups"].values()])
        p["root"] = root
