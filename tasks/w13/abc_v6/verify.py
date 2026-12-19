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


def signed_transfer(req, inputs):
    """Resolve extensions without an action key or position. Input is a keyed set of released excerpts."""
    mode = [line.split(",") for line in inputs if line.startswith("SR-")]
    if len(mode) != 2:
        return None
    service = req["business_context"].split()[1].strip(".")
    hand = next((a for a in mode if a[1] == service and a[-1] == "signed"), None)
    if not hand:
        return None
    letter = next((a for a in mode if a[1] == hand[2]), None)
    if not letter:
        return None
    _, _, method, box, cut = letter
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
    for p in t["points"]:
        if not p["object"].startswith("XREQ-"):
            continue
        keys = [t["nodes"][k] for k in p["leaves"]]
        rows = [v["anchor"] for v in keys if not v.get("envelope")]
        req = next(v["envelope"] for v in keys if v.get("envelope"))
        base = signed_transfer(req, rows)
        require(base == pairs(p["transfer"] or {}), p["point_id"])
        for line in rows:
            if line.startswith("SR-"):
                require(
                    signed_transfer(req, [x for x in rows if line != x]) is None,
                    "unresolved letter",
                )
        edited = [
            x.replace(",counterfoil,", ",direct,")
            if ",counterfoil," in x
            else x.replace(",direct,", ",counterfoil,")
            for x in rows
        ]
        alt = signed_transfer(req, edited)
        require(
            alt is not None
            and alt != base
            and signed_transfer(req, rows + ["unrelated booking"]) == base,
            "letter mutation",
        )
        count += 1
    require(count == 45, "extension")
    return count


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
            from .orders import opts

            direct = opts(p["object"])[0] == "direct"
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
