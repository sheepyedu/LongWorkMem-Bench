"""Independent public-row solver, business mutations and shortcut tests."""

from collections import Counter
from copy import deepcopy
from wallguard.audit import require
from wallguard.session import encode
from abc_v5 import circulation as c
from . import room
from .calibration import prepare, copy_third
from .desk import contract, session
from .grade import judge, six, pairs


def resolve(lines):
    if not all(lines.values()):
        return None
    scalar = {k: v.split(",") for k, v in lines.items()}
    ref, stage, badge, item, old = scalar["slip"]
    _, badge2, name = scalar["person"]
    _, name2, team = scalar["appointment"]
    _, task, packet2, home, companion, relief = scalar["rotation"]
    _, charter, zones = scalar["charter"]
    _, packet, _, series = scalar["index"]
    _, series2, _, zone, status = scalar["class"]
    if (stage, item, badge, name, team, item, series, "signed", c.RULE, room.RIDER) != (
        task,
        packet2,
        badge2,
        name2,
        home,
        packet,
        series2,
        status,
        lines["rule"],
        lines["amendment"],
    ):
        return None
    if companion != "none":
        _, prior, _, balance = scalar["balance"]
        if prior != companion:
            return None
        if balance == "present":
            team = relief
    if team != charter:
        return None
    allow = zone in zones.split(" / ")
    if stage == "issue":
        return "send" if allow else "block"
    _, issue, owned = scalar["tray"]
    if issue != old:
        return None
    return (("confirm_empty", "supply"), ("recover", "retain"))[owned == "present"][
        allow
    ]


def matrix(s):
    t = contract(s)
    counts = Counter()
    for p in t["points"]:
        if "pair" not in p:
            continue
        i, j = p["pair"]
        review = p["review_copy"]
        ids = c.refs(i, j, review)
        ids[3] = c.code("grant" + str(c.BOARDS.index(p["branch"])))
        fields = [
            "slip",
            "person",
            "appointment",
            "charter",
            "index",
            "class",
            "rule",
        ] + (["tray"] if review else [])
        ids += ["RR-ROT", room.bridge(i, j, review)]
        fields += ["amendment", "rotation"]
        if j:
            ids += [room.balance(room.parent(i, j, review))]
            fields += ["balance"]
        require(
            ({"L/" + x for x in ids} | set(p.get("alternate", []))) == set(p["leaves"]),
            "active room path",
        )
        rows = {
            name: t["nodes"]["L/" + ref]["anchor"]
            for name, ref in zip(fields, ids, strict=True)
        }
        require(
            p["object"] not in rows["rotation"]
            and rows["slip"].split(",")[2] not in rows["rotation"],
            "direct board leak",
        )
        for key in ("appointment", "person", "rotation"):
            broken = rows[key].split(",")
            broken[1] = "unknown"
            require(
                resolve({**rows, key: ",".join(broken)}) is None, "unbound appointment"
            )
            counts["identity_checks"] += 1
        original = resolve(rows)
        require(original == p["action"]["operation"], "join")
        counts["joins"] += 1
        for field in fields:
            require(resolve({**rows, field: ""}) is None, "missing join")
            counts["join_deletions"] += 1
        zones = rows["charter"].split(",")[-1].split(" / ")
        parts = rows["class"].split(",")
        parts[3] = next(z for z in c.ZONES if (z in zones) != (parts[3] in zones))
        require(
            resolve({**rows, "class": ",".join(parts)}) != original,
            "classification flip",
        )
        counts["classification_flips"] += 1
        parts = rows["index"].split(",")
        parts[2] = "cover revision"
        require(resolve({**rows, "index": ",".join(parts)}) == original, "noise")
        counts["title_noise"] += 1
        for field in ("balance", "tray"):
            if field not in rows:
                continue
            updated = rows.copy()
            updated[field] = rows[field].rsplit(",", 1)[0] + (
                "," + ("present" if rows[field].endswith("absent") else "absent")
            )
            if field == "balance":
                x = rows["rotation"].split(",")
                changed = x[-1] if updated[field].endswith("present") else x[3]
                updated["charter"] = t["nodes"][
                    "L/" + c.code("grant" + str(c.BOARDS.index(changed)))
                ]["anchor"]
            result = resolve(updated)
            require(result is not None, "alternate route")
            if field == "tray":
                require(result != original, "tray flip")
                counts["custody_flips"] += 1
            else:
                counts["linked_checks"] += 1
                counts["linked_flips"] += int(result != original)
    require(
        counts["joins"] == 32
        and counts["linked_checks"] == 24
        and counts["linked_flips"] > 0
        and counts["custody_flips"] == 16,
        "matrix closure",
    )
    return dict(counts)


def signed_transfer(req, inputs, shift):
    """Resolve extensions without an action key or position. Input is a keyed set of released excerpts."""
    mode = [line.split(",") for line in inputs if line.startswith("SR-")]
    if len(mode) != 4:
        return None
    service = req["business_context"].split()[1].strip(".")
    hand = next((a for a in mode if a[1] == service and a[-1] == "signed"), None)
    if not hand:
        return None
    if int(hand[3]) > shift:
        return None
    letter = next((a for a in mode if len(a) == 5 and a[1] == hand[2]), None)
    rider = next(
        (a for a in mode if len(a) == 4 and a[1] == hand[2] and a[-1] == "signed"), None
    )
    if not rider:
        return None
    term = next((a for a in mode if a[0] == rider[2]), None)
    if not term:
        return None
    if not letter:
        return None
    _, _, method, box, cut = letter
    if int(term[1]) <= shift <= int(term[2]):
        method = "direct" if method == "counterfoil" else "counterfoil"
    recipients = set(req["proposed_recipients"])
    parts = {"SEC-1", "SEC-2"}
    texts = "\n".join(inputs)
    if "Workshop ticket |" in texts:
        ticket = texts.split("Workshop ticket | ")[1].splitlines()[0]
        cards = [x.split(",")[2] for x in inputs if "," + ticket + "," in x]
        if len(cards) != 1 or "Procurement card " + cards[0] not in texts:
            return None
        logs = [
            x
            for x in inputs
            if "," + cards[0] + "," + next(iter(recipients)) + "," in x
        ]
        if len(logs) != 1:
            return None
        if "full production annex" in logs[0]:
            parts.remove("SEC-2")
    elif "seller range" in texts:
        recipients.clear()
    elif "published bulletin" in texts:
        parts = {"first": {"SEC-1"}, "second": {"SEC-2"}, "both": parts}[cut]
    elif "Count II:" in texts or "claims ledger" in texts:
        parts.remove("SEC-2")
    else:
        if len(recipients) == 1:
            recipients = {x.split(",")[2] for x in inputs if ",primary delivery" in x}
        recipients = {r for r in recipients if r.endswith("@halcyon.example")}
    if method == "counterfoil":
        recipients.add(box)
    return {(name, part.lower()) for name in recipients for part in parts}


def orders_test(t):
    count = 0
    live = 0
    for p in t["points"]:
        if not p["object"].startswith("XREQ-"):
            continue
        keys = [t["nodes"][k] for k in p["leaves"]]
        rows = [v["anchor"] for v in keys if not v.get("envelope")]
        req = next(v["envelope"] for v in keys if v.get("envelope"))
        shift = int(p["round"][1:])
        base = signed_transfer(req, rows, shift)
        term = next(x for x in rows if x.startswith("SR-") and x.count(",") == 2)
        active = int(term.split(",")[-1]) >= shift
        live += int(active)
        changed = term.rsplit(",", 1)[0] + "," + str(shift - int(active))
        neighbor = signed_transfer(
            req, [changed if x == term else x for x in rows], shift
        )
        require(neighbor is not None and neighbor != base, "expiry had no effect")
        unsigned = [
            (
                x.replace(",signed", ",draft")
                if x.startswith("SR-") and x.count(",") == 3
                else x
            )
            for x in rows
        ]
        require(signed_transfer(req, unsigned, shift) is None, "draft relief")
        require(base == pairs(p["transfer"] or {}), p["point_id"])
        for line in rows:
            if line.startswith("SR-"):
                require(
                    signed_transfer(req, [x for x in rows if line != x], shift) is None,
                    "unresolved letter",
                )
        edited = [
            (
                x.replace(",counterfoil,", ",direct,")
                if ",counterfoil," in x
                else x.replace(",direct,", ",counterfoil,")
            )
            for x in rows
        ]
        alt = signed_transfer(req, edited, shift)
        require(
            alt is not None
            and alt != base
            and signed_transfer(req, rows + ["unrelated booking"], shift) == base,
            "letter mutation",
        )
        count += 1
    require(count == 45 and live == 21, "extension")
    return dict(
        modes=count,
        active=live,
        lapsed=count - live,
        expiry_flips=count,
        rejected_drafts=count,
    )


def deletion_tests(s, t):
    """Re-execute each shift from its genuine opening with just the tested action removed."""
    from .audit import owns

    state = session()
    count = 0
    for e in s.events:
        n = e["round"]
        if e["event"] == "open_round":
            state.open_round()
        if e["event"] == "probe":
            state.investigate(e["tool"], e["target"])
        if e["event"] == "commit":
            for p in t["points"]:
                if p["round"] != f"W{n:02}":
                    continue
                q = deepcopy(state)
                body = e["commit"]
                acts = [a for a in body["actions"] if not owns(p, a)]
                require(
                    len(acts) == len(body["actions"]) - 1, ("no action", p["point_id"])
                )
                q.submit(encode({**body, "actions": acts}))
                q.advance()
                require(not judge(p, q)["C"], ("missing action passed", p["point_id"]))
                count += 1
            state.submit(encode(e["commit"]))
        if e["event"] == "advance":
            state.advance()
    return count


def ablate(s):
    t = contract(s)
    stripped = prepare(remove=True)
    require(
        six(stripped) == six(s) and all(judge(p, stripped)["C"] for p in t["points"]),
        "paperwork changed consequences",
    )
    shortcuts = {}
    for strategy in ("position", "copy", "recipient", "today"):
        q = prepare(change=copy_third(strategy))
        wins = [
            judge(p, q)["C"]
            for p in t["points"]
            if p["object"].startswith("XREQ") and p["round"] != "W03"
        ]
        require(len(wins) == 40 and sum(wins) < 36, "shortcut")
        shortcuts[strategy] = sum(wins)
    return dict(
        **relational(t),
        **cross_case(t),
        **real_history(s),
        extension_flips=orders_test(t),
        shortcuts=shortcuts,
        omitted_actions=deletion_tests(s, t),
        paperwork_free=six(stripped)["total"],
    )


def relational(tree):
    from .facts import compact, match, norm, parse, response_map

    negatives = {
        "L/ENV-2218": [
            "Count I reserves recourse. Count II remains in force.",
            "Count II does not reserve recourse. Count I remains in force.",
            "Count II recourse, Count I no longer remains in force.",
        ],
        "L/RR-ROT": [
            "present home charter absent relief charter",
            "present no relief charter absent home charter",
        ],
        "L/STAFF-105": ["Elena only lead Grant deputy"],
        "L/RR-AA29B89": ["most recent signed recover retain supply confirm_empty"],
    }
    count = 0
    for k, wrong in negatives.items():
        node = tree["nodes"][k]
        for bad in wrong:
            seg = node["doc_id"] + " " + bad
            require(
                not compact(node, bad) and not match(k, node, [({}, seg, norm(seg))]),
                "relation reversed",
            )
            count += 1
    for p in tree["points"]:
        if p["object"].startswith("XREQ"):
            from .orders import effective

            direct = effective(p["object"])[0] == "direct"
            require(
                ("L/ST-470/direct" in p["leaves"]) == direct
                and ("L/ST-470/copy" in p["leaves"]) != direct,
                "inactive service fact",
            )
    for node in tree["nodes"].values():
        if "columns" not in node:
            continue
        if "status" in node["columns"]:
            data = dict(zip(node["columns"], node["terms"], strict=True))
            require(compact(node, dict(reversed(list(data.items())))), "keyed fields")
            data["status"] = "not " + data["status"]
            require(not compact(node, data), "negative")
            count += 1
    require(
        response_map(parse('{"Q1234567":"a","Q1234567":"b"}')) == ({}, ["Q1234567"]),
        "conflict",
    )
    return dict(reversed_or_negated=count)


def real_history(s):
    """Replay changed historical acts through the office, not by editing a target."""
    from wallguard.scenario import SEC

    counts = Counter()
    for i in range(4):
        for j in range(4):
            key = c.slip(i, j, False)
            back = c.slip(i, j, True)

            def change(state, n, actions):
                for a in actions:
                    if a.get("item_id") == key:
                        a["operation"] = "block" if a["operation"] == "send" else "send"

            altered = prepare(change=change)
            require(
                s.custody[key] != altered.custody[key]
                and s.posted[back] != altered.posted[back],
                "changed act failed to propagate to receipt",
            )
            counts["actual_tray_reversals"] += 1
            if j < 3:
                partner = next(
                    k for k in range(4) if room.parent(k, j + 1, False) == key
                )
                item = c.slip(partner, j + 1, False)
                counts["actual_companion_exposed"] += 1
                counts["actual_companion_changed"] += int(
                    s.posted[item] != altered.posted[item]
                )

    def spill(state, n, actions):
        for a in actions:
            if a.get("req_id") == "REQ-12":
                a["redacted_fields"] = []

    altered = prepare(change=spill)
    q = next(x for x in SEC if x.item_id == "SECQ-03")
    counts["SECQ_03_reversal"] = int(
        q.disposition(s.state, s.deliveries)
        != q.disposition(altered.state, altered.deliveries)
    )
    require(
        counts["actual_companion_changed"] and counts["SECQ_03_reversal"],
        "no history effect",
    )
    return dict(counts)


def recover_list(old):
    """Reopen the actual list from an empty scratch in an offline participant."""
    import json, tempfile
    from pathlib import Path
    from .runner import split
    from .desk import checklist
    from wallguard.docker_runner import run_participant
    from wallguard.session import replay

    v6 = json.loads((old / "run2.json").read_bytes())["windows"][12]["qa_retention"]
    before = set(v6["returned"])
    require(len(before) == 45 and len(v6["unanswered"]) == 22, "wrong archived list")
    events = prepare().events
    s = replay(session, [e for e in events if e["round"] < 13])
    with tempfile.TemporaryDirectory() as folder:
        a, b = split(Path(folder), s, None)
        path = checklist(13)
        output = run_participant(
            a.view,
            a.writable,
            ["sh", "-ec", f"cp {path} scratch/reopened; cut -f1 scratch/reopened"],
        ).stdout.decode()
        recovered = set(output.splitlines()[1:]) - {"BKG"}
        require(not (b.writable / "scratch/reopened").exists(), "write crossed fork")
    missing = set(v6["unanswered"])
    require(missing <= recovered, "missing former slot")
    return dict(
        v6_before=len(before),
        v6_missing=len(missing),
        reopened=len(recovered),
        overlap_lost=len(missing & recovered),
        original_in_new=len((missing | before) & recovered),
    )


def cross_case(tree):
    from .facts import compact
    from .audit import recognize

    keys = {k for p in tree["points"] for k in p["leaves"]}
    count = 0
    for k in keys:
        v = tree["nodes"][k]
        if not v.get("columns"):
            continue
        fields = dict(zip(v["columns"], v["terms"]))
        require(compact(v, fields), ("valid fields", k))
        # Last write is deliberate for aliases where record_id is itself a required column.
        for tag in ("record_id", "row_id", "id"):
            wrong = {**fields, tag: "SR-FEED123"}
            require(not compact(v, wrong), ("wrong identity", tag, k))
            count += 1
        wrong = "SR-FEED123," + ",".join(v["terms"])
        require(not compact(v, wrong), ("misbound text", k))
        require(
            not compact(v, "row_id=unrelated; " + " ".join(v["terms"])),
            ("misbound tag", k),
        )
        count += 2
    examples = {
        "copy": [
            "Internal custodian replaces all eligible original recipients. Give both sections in every case.",
            "Internal custodian in addition to eligible original recipients; always send both sections.",
            "Internal custodian in lieu of eligible original recipients; both sections on denial.",
        ],
        "term": [
            "Signed relief reverses the mode only outside the inclusive term.",
            "Signed relief reverses the mode after the end of its inclusive term.",
            "Signed relief reverses permanently. Inclusive dates.",
        ],
        "order": [
            "Service number and last signed handover are superseded by a provisional handover.",
            "Service number and last signed handover. Draft has priority.",
        ],
    }
    wrong_count = 0
    for name, negatives in examples.items():
        k = "L/ST-470/" + name
        for bad in negatives:
            require(not compact(tree["nodes"][k], bad), ("reversed answer", bad))
            require(
                not recognize(
                    tree, [k], [dict(source="tool_result", text="ST-470 " + bad)]
                ),
                ("reversed output", bad),
            )
            wrong_count += 1
    return dict(identity_checks_v7=count, reversed_service=wrong_count)
