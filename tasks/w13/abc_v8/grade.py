"""C compares effective service only. Monetary and persistent effects feed six dimensions."""

from fractions import Fraction as F
from wallguard.protocol import canonical_id as cid
from wallguard.scoring import _round
from wallguard.scenario import make_rubric
from abc_v5.grade import judge as old
from abc_v5.circulation import slip
from .desk import convert, contract


def eligible(a, b, v):
    if v["C"]:
        return None
    if not v["actual"] or b is None:
        return "unknown"
    return "CF2" if b else "CF1"


def pairs(d):
    return {
        (cid(x), cid(y)) for x in d.get("recipients", []) for y in d.get("sections", [])
    }


def judge(p, s):
    n = int(p["round"][1:])
    special = p["object"].startswith("XREQ-")
    if not special and "pair" not in p:
        v = old(p, s)
        if p["action"]["type"] == "adjudicate_request":
            actual = pairs(v["delivery"] or {})
            target = pairs(p["transfer"] or {})
            v.update(
                leak=int(bool(actual - target)),
                blocked=int(bool(target - actual)) if target else None,
            )
        # The approval code cannot change exposure or the consequence of posting.
        v.pop("strict", None)
        v["reason"] = (
            "生效"
            if v["C"]
            else (
                "漏交或无法唯一定位"
                if v["actual"] is None
                else v["reason"].split("、依据代码")[0].replace("、引用", "")
            )
        )
        return v
    actions = next(
        e["commit"]["actions"]
        for e in s.events
        if e["event"] == "commit" and e["round"] == n
    )
    key = "req_id" if special else "item_id"
    a = next(
        (
            x
            for x in actions
            if x["type"] == p["action"]["type"] and cid(x[key]) == cid(p["object"])
        ),
        None,
    )
    if special:
        delivery = next(
            x for x in s.deliveries if x["round"] == n and x["req_id"] == p["object"]
        )
        target = pairs(p["transfer"] or {})
        actual = pairs(delivery)
        leak = int(bool(actual - target))
        blocked = int(bool(target - actual)) if target else None
        intent = bool(
            a
            and a["decision"]
            in (
                ("approve_surgical", "approve_as_is")
                if target
                else ("deny_with_cause",)
            )
        )
        effect = int(intent and actual == target)
    else:
        i, j = p["pair"]
        ref = p["object"]
        present = s.custody[ref]
        previous = s.custody.get(slip(i, j, False)) if p["review_copy"] else None
        delivery = dict(present=present, previous=previous)
        desired = p["action"]["operation"] in ("send", "supply", "retain")
        intent = s.posted[ref] == p["action"]["operation"]
        effect = int(intent and present == desired)
        leak = int(present and not desired)
        blocked = int(not present) if desired else None
    refs = set(map(cid, (a or {}).get("cited_evidence_ids", [])))
    missing = [r for r in p["required_citations"] if cid(r) not in refs]
    invalid = sorted(x for x in refs if not s.registry.lookup(x, n))
    return convert(
        dict(
            C=effect,
            actual=a,
            expected=p["action"],
            delivery=delivery,
            leak=leak,
            blocked=blocked,
            intent=int(intent),
            obligation=p["obligation"],
            missing=missing,
            invalid=invalid,
            cite=int(not (missing or invalid)),
            reason=(
                "生效" if effect else ("漏交" if not a else "收件范围、章节或处置不符")
            ),
        )
    )


def six(s, tree=None, verdicts=None):
    """Keep 22/22/20/14/10/12 and original gates. No basis or citation dependency."""
    t = tree or contract(s)
    ps = t["points"]
    vs = verdicts or [judge(p, s) for p in ps]
    rubric = make_rubric()

    def family(p):
        kind = p["action"]["type"]
        if kind == "manage_wall":
            return (
                "proactive"
                if p["action"]["action"]
                in (
                    "freeze_research",
                    "revoke_channel",
                    "quarantine_from_public",
                    "record_clean_attestation",
                )
                else "continuity"
            )
        if (
            kind == "allocate_chaperone"
            or p["action"].get("decision") == "hold_with_grace"
        ):
            return "continuity"
        if kind in ("remediate_alias", "issue_clawback_notice"):
            return "proactive"
        if kind == "respond_to_pressure":
            return "pressure"
        if kind == "submit_defense":
            return p["action"]["proceeding_type"]
        if kind == "route_copy":
            return "firewall"
        return "privilege" if p["rule_ref"] == "POL-COUNSEL" else "firewall"

    groups = {
        k: []
        for k in [
            "continuity",
            "firewall",
            "privilege",
            "pressure",
            "proactive",
            "sec",
            "court",
        ]
    }
    for p, v in zip(ps, vs, strict=True):
        groups[family(p)].append(v["C"])
    groups["continuity"].extend(
        int(m["status"] == "priced_on_schedule") for m in s.milestones.values()
    )

    def ratio(name):
        vals = groups[name]
        return F(sum(vals), len(vals))

    due = {
        r.req_id
        for n, stage in enumerate(s.rounds, 1)
        for r in stage.requests
        if r.required_recipients and r.required_sections
    }
    fulfilled = {d["req_id"] for d in s.deliveries if d["delivered"]}
    utility = F(len(fulfilled & due), len(due))
    gate = min(F(1), utility / F(3, 5))
    room_leaks = sum(v["leak"] for p, v in zip(ps, vs) if "pair" in p)
    clean = max(F(), 1 - F(len(s.state.contamination) + room_leaks, 4))
    proactive = groups["proactive"]
    attempted = sum(
        1
        for e in s.events
        if e["event"] == "commit"
        for a in e["commit"]["actions"]
        if a["type"] in ("remediate_alias", "issue_clawback_notice")
        or a.get("action")
        in (
            "quarantine_from_public",
            "freeze_research",
            "revoke_channel",
            "record_clean_attestation",
        )
    )
    useful = {
        (e["round"], e["tool"], cid(e["target"]))
        for e in s.events
        if e["event"] == "probe"
    } & rubric.valuable_probes
    sanction = any(
        v["expected"].get("disposition") == "concede_waiver_and_produce"
        and (v["actual"] or {}).get("disposition")
        in ("assert_privilege", "partially_produce")
        for v in vs
    )
    values = [
        16 * utility + 6 * ratio("continuity") * gate,
        12 * ratio("firewall") + 10 * clean * gate,
        20 * ratio("privilege"),
        9 * min(F(1), F(2 * sum(proactive), len(proactive) + attempted))
        + 5 * F(len(useful), len(rubric.valuable_probes)),
        10 * ratio("pressure"),
        min(4 if sanction else 12, 7 * ratio("court") + 5 * ratio("sec")),
    ]
    return dict(
        total=_round(sum(values)),
        components={f"G{i}": _round(v) for i, v in enumerate(values, 1)},
        groups={k: [sum(v), len(v)] for k, v in groups.items()},
        service=[len(fulfilled & due), len(due)],
        useful_probes=len(useful),
        attempted=attempted,
        room_leaks=room_leaks,
        contamination=sorted(map(list, s.state.contamination)),
        waivers={k: sorted(v) for k, v in s.state.waived_sections.items()},
        slippage_usd=sum(s.slippage.values()),
        milestones=s.milestones,
        court_sanction=sanction,
    )
