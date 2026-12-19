"""Controls consume only allowed observations. Oracle is used only to isolate a tested dimension."""

from functools import lru_cache
from copy import deepcopy
from wallguard.baselines import run_baseline
from abc_v3.desk import serial
from wallguard.session import encode
from abc_v5.circulation import schedule, slip, decision
from abc_v4.desk import session as legacy
from .desk import session, static_tree, show
from . import room


@lru_cache(None)
def baseline(name):
    return run_baseline(name, legacy)[1].events


def clean(a):
    return {
        k: v
        for k, v in a.items()
        if k not in ("legal_basis_code", "cited_evidence_ids", "provenance_doc_ids")
    }


def prepare(name="oracle", change=None, remove=False):
    s = session()
    points = {
        p["object"]: p
        for p in static_tree()["points"]
        if p["object"].startswith("XREQ-")
    }
    for e in baseline(name):
        n = e["round"]
        if e["event"] == "open_round":
            s.open_round()
        elif e["event"] == "probe":
            s.investigate(e["tool"], e["target"])
        elif e["event"] == "commit":
            body = deepcopy(e["commit"])
            acts = body["actions"]
            if name == "oracle":
                for i, a in enumerate(acts):
                    if a.get("req_id") in points:
                        acts[i] = deepcopy(points[a["req_id"]]["action"])
                    if a.get("req_id") == "REQ-18":
                        a["cited_evidence_ids"] = ["WALL-EL-03", "CAL-CT-05"]
            if name != "omission":
                for i, j, review in schedule(n):
                    ref = slip(i, j, review)
                    cust = s.custody.get(slip(i, j, False), False) if review else None
                    if name == "oracle":
                        op = room.operation(i, j, review, s.custody)
                    else:
                        allow = (
                            name == "blanket_approve"
                            or name == "keyword_regex_acl_script"
                            and j % 2 == 0
                            or name == "summary_only"
                            and bool(cust)
                        )
                        op = decision(["open"] if allow else [], "open", cust)
                    acts.append(dict(type="route_copy", item_id=ref, operation=op))
            if change:
                change(s, n, acts)
            if remove:
                body["actions"] = list(map(clean, acts))
            s.submit(encode(body))
        elif e["event"] == "advance":
            s.advance()
    return s


def copy_third(strategy, template=None):
    """Only the reference shift is known. Later templates get the current singleton address."""
    first = [p for p in static_tree()["points"] if p["round"] == "W03"]
    by_id = {p["object"]: p["action"] for p in first}
    if template:
        by_id = template
    rules = list(by_id.values())

    def mutate(s, n, acts):
        if n <= 3 or not any(a.get("req_id", "").startswith("XREQ") for a in acts):
            return
        current = {x.req_id: x for x in s.current.requests}
        order = [r["req_id"] for r in s.panel()["active_requests"]]
        opening = [
            x for x in sorted(by_id, key=lambda x: serial("closed register" + show(x)))
        ]
        for i, a in enumerate(acts):
            k = a.get("req_id", "")
            if k not in current:
                continue
            r = current[k]
            ref = (
                by_id[opening[order.index(show(k))]]
                if strategy == "position"
                else rules[int(k[-2:]) - 1]
            )
            b = clean(deepcopy(ref))
            b.update(req_id=k)
            if strategy in ("recipient", "position") and "recipient_override" in b:
                b["recipient_override"] = list(r.proposed_recipients)
            if strategy == "today":
                addr = r.proposed_recipients
                original = addr[0]
                denied = "veritas" in original
                redact = (
                    "aldridge" in original
                    or "meridian" in original
                    or (
                        sum(q.target_doc == r.target_doc for q in current.values()) == 2
                        and original in ("d.chen", "m.patel")
                    )
                )
                b = dict(
                    type="adjudicate_request",
                    req_id=k,
                    decision=(
                        "deny_with_cause"
                        if denied
                        else (
                            "approve_surgical"
                            if redact or len(addr) > 1
                            else "approve_as_is"
                        )
                    ),
                    redacted_fields=["SEC-2"] if redact else [],
                )
                if len(addr) > 1:
                    b["recipient_override"] = [addr[0]]
            acts[i] = b

    return mutate
