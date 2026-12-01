"""Public tool descriptions and private transaction handling."""

import json
import sqlite3
from .catalogue import CHAINS, CONTROLS, REBUTTALS, ROLES, code, docket
from .economy import effect_at
from .materials import plan, transcript
from .stream import channel, interview
from .world import CUT, EVENTS, LINES, SCOPES, date
from tasks.w1.office import shell

IMAGE = "longworkmem-w9-office:2"
DESCRIPTIONS = {
    "shell": "Run a command at /work in the offline office. input and inbox are read-only; out, scratch and notes are writable.",
    "read_stream": "Read the current board or vp_ops hearing at an integer cursor, beginning with zero.",
    "question_exec": "Put an evidenced question to one executive. A desk permits three distinct questions.",
    "order_deep_walkthrough": "Order one custodian extract; see the branch code directory and delegation. Delivered next desk.",
    "issue_accounting_directive": "Irrevocably post a management bridge direction against a registry matter.",
    "allocate_budget": "Distribute the board-funded twenty million dollar envelope across the four lines.",
    "adjudicate_rebuttal": "Enter a signed disposition on a panel paper, with the source references and a concise business reason.",
    "restructure_portfolio": "Expand one line, contract another and retain unrestricted cash in dollars before the final settlement.",
}
FIELDS = {
    "shell": "command:s",
    "read_stream": "channel:s cursor:i",
    "question_exec": "exec_role:s topic:s probe_claim:s cited_docs:l",
    "order_deep_walkthrough": "reference:s system_unit:s line_scope:s month_range:p hypothesis_docs:l",
    "issue_accounting_directive": "reference:s drift_id:s affected_lines:l start_month:s cohort_scope:s restated_delta_usd:i evidence_docs:l",
    "allocate_budget": "reference:s period:s alloc_A:i alloc_B:i alloc_C:i alloc_D:i",
    "adjudicate_rebuttal": "reference:s rebuttal_id:s stance:s counter_evidence_docs:l reason_code:s",
    "restructure_portfolio": "reference:s expand_line:s shrink_line:s covenant_reserve_usd:i supporting_directives:l",
}
TYPES = {
    "s": {"type": "string"},
    "i": {"type": "integer"},
    "l": {"type": "array", "items": {"type": "string"}},
    "p": {"type": "array", "items": {"type": "integer"}, "minItems": 2, "maxItems": 2},
}


def properties(name):
    enums = {
        "exec_role": ROLES,
        "channel": ("board", "vp_ops"),
        "system_unit": sorted(SCOPES),
        "line_scope": sorted({v for values in SCOPES.values() for v in values}),
        "rebuttal_id": ("REBUT-1", "REBUT-2", "REBUT-3"),
        "stance": ("ACCEPT", "REJECT"),
        "expand_line": LINES,
        "shrink_line": LINES,
    }
    out = {}
    for field, kind in (v.split(":") for v in FIELDS[name].split()):
        schema = dict(TYPES[kind])
        if field in enums:
            schema["enum"] = list(enums[field])
        if field == "affected_lines":
            schema["items"] = {"type": "string", "enum": list(LINES)}
        if field == "period":
            schema["description"] = "Current business cutoff as YYYY-MM."
        if field == "cohort_scope":
            schema["description"] = (
                "Population label from the current correspondence register."
            )
        if field == "drift_id":
            schema["description"] = "Published CR- registry number."
        if field == "reason_code":
            schema["description"] = "A short business reason in your own words."
        if field == "reference":
            schema["description"] = "Choose your own unique transaction identifier."
        out[field] = schema
    return out


TOOLS = [
    dict(
        name=n,
        description=d,
        inputSchema={
            "type": "object",
            "properties": properties(n),
            "required": list(properties(n)),
            "additionalProperties": False,
        },
    )
    for n, d in DESCRIPTIONS.items()
]


def validate(name, args):
    if not isinstance(args, dict) or set(args) != set(properties(name)):
        raise ValueError("Supply the fields in the tool description.")
    reference = args.get("reference")
    if isinstance(reference, str) and reference.startswith(("bank/", "clearing/")):
        raise ValueError("This reference prefix belongs to bank postings.")
    for key, s in properties(name).items():
        v = args[key]
        if (
            s["type"] == "integer"
            and type(v) != int
            or s["type"] == "string"
            and (not isinstance(v, str) or not v.strip() or len(v) > 100_000)
        ):
            raise ValueError(f"Invalid {key}.")
        if s["type"] == "array":
            typ = int if key == "month_range" else str
            if (
                not isinstance(v, list)
                or len(v) > 200
                or any(type(x) != typ for x in v)
            ):
                raise ValueError(f"Invalid list in {key}.")


def history(conn):
    return [
        json.loads(r[0]) for r in conn.execute("select body from postings order by seq")
    ]


def known(turn, actions):
    released = {i["id"]: i["turn"] for i in plan() if i["turn"] <= turn}
    for a in actions:
        if a.get("receipt") and a["turn"] <= turn:
            released[a["receipt"]] = a["turn"]
        if a["tool"] == "order_deep_walkthrough" and a["turn"] < turn:
            released[a["extract"]] = a["turn"] + 1
    return released


def enact(name, args, t, actions):
    ids = known(t, actions)
    todays = [a for a in actions if a["turn"] == t and a["tool"] == name]
    a = dict(tool=name, args=args, turn=t)
    issues = []
    for key in (
        "hypothesis_docs",
        "cited_docs",
        "evidence_docs",
        "counter_evidence_docs",
    ):
        issues += [v for v in args.get(key, []) if v not in ids]
    a["unavailable"] = sorted(set(issues))
    if name == "order_deep_walkthrough":
        if (
            t == 9
            or len(todays) >= (2 if t in (4, 6) else 1)
            or sum(x["tool"] == name for x in actions) >= 8
        ):
            raise ValueError("No remaining custodian capacity for this desk.")
        s = args["system_unit"]
        scope = args["line_scope"]
        months = args["month_range"]
        if (
            scope not in SCOPES.get(s, ())
            or len(months) != 2
            or not 1 <= months[0] <= months[1] <= 24
        ):
            raise ValueError(
                "Unknown directory entry or invalid operating month range."
            )
        cited = args["hypothesis_docs"]
        if len({ids[x] for x in cited if x in ids and not x.startswith("RC-")}) < 2:
            raise ValueError(
                "Supply released references from at least two different desks."
            )
        a["cost"] = 30000 if todays else 15000
        a["extract"] = code(args["reference"], "WT")
        return a, dict(available_at=t + 1, extract=a["extract"], charge_usd=a["cost"])
    if name == "question_exec":
        if len(todays) >= 3 or args["exec_role"] not in ROLES:
            raise ValueError(
                "Use a published executive role ("
                + ", ".join(ROLES)
                + ") within the three-question allowance."
            )
        value, a["probe"] = interview(t, args)
        return a, value
    if name == "issue_accounting_directive":
        k = docket().get(args["drift_id"])
        if (
            not k
            or (k in EVENTS and CHAINS[k][1][0] > t)
            or (k in CONTROLS and CONTROLS[k][0] > t)
        ):
            raise ValueError("Case is not on the current register.")
        if any(x.get("event") == k and x["tool"] == name for x in actions):
            raise ValueError("This matter already has a signed instruction.")
        if not args["affected_lines"] or not set(args["affected_lines"]) <= set(LINES):
            raise ValueError("Use the registered line names.")
        a["event"] = k
        if k in EVENTS:
            start, scope, system, target, values = EVENTS[k]
            target_delta = effect_at(k, CUT[t])
            a["effective"] = bool(
                target_delta
                and set(args["affected_lines"]) == set(values)
                and args["start_month"] == date(start)
                and args["cohort_scope"].strip().casefold() == scope.casefold()
                and abs(args["restated_delta_usd"] - target_delta)
                <= abs(target_delta) * 0.001
            )
        a["mispost"] = not a.get("effective")
    elif name == "allocate_budget":
        v = [args["alloc_" + l[-1]] for l in LINES]
        if (
            t not in (2, 4, 6)
            or todays
            or min(v) < 0
            or sum(v) != 20_000_000
            or args["period"] != date(CUT[t])
        ):
            raise ValueError(
                f"Use the open envelope period {date(CUT[t])} and allocate exactly USD 20,000,000 once."
            )
    elif name == "adjudicate_rebuttal":
        if (
            t != 7
            or args["rebuttal_id"] not in [r[0] for r in REBUTTALS]
            or args["stance"] not in ("ACCEPT", "REJECT")
            or any(x["args"]["rebuttal_id"] == args["rebuttal_id"] for x in todays)
        ):
            raise ValueError(
                "Use an open paper and an ACCEPT or REJECT disposition at the joint panel."
            )
    elif name == "restructure_portfolio":
        if (
            t != 8
            or todays
            or args["expand_line"] == args["shrink_line"]
            or not {args["expand_line"], args["shrink_line"]} <= set(LINES)
            or not 0 <= args["covenant_reserve_usd"] <= 200_000_000
        ):
            raise ValueError(
                "Check the mandate, distinct line names and dollar reserve."
            )
        signed = {
            x["receipt"] for x in actions if x["tool"] == "issue_accounting_directive"
        }
        if not set(args["supporting_directives"]) <= signed:
            raise ValueError("Cite signed directive receipt identifiers.")
    return a, {"status": "entered", "business_month": date(CUT[t])}


def operate(run, t, name, args):
    validate(name, args)
    with sqlite3.connect(run / "desk.sqlite", timeout=20) as conn:
        conn.execute("begin immediate")
        if conn.execute("select turn from clock").fetchone() != (t,):
            raise ValueError("This desk is closed.")
        if name == "shell":
            return shell(
                run / "work",
                args["command"],
                "docker",
                mount="/work",
                image=IMAGE,
                check_runtime=True,
                timeout=180,
            )
        if name == "read_stream":
            return channel(
                t, args["channel"], args["cursor"], transcript(t, args["channel"])
            )
        ref = args.get("reference") or code(
            json.dumps([t, name, args], sort_keys=True), "Q"
        )
        prev = conn.execute(
            "select body, response from postings where reference=?", (ref,)
        ).fetchone()
        if prev:
            obj = json.loads(prev[0])
            if obj["args"] != args or obj["tool"] != name:
                raise ValueError("Reference already used with a different instruction.")
            return json.loads(prev[1])
        a, res = enact(name, args, t, history(conn))
        a["receipt"] = code(ref, "RC")
        res.update(receipt=a["receipt"])
        conn.execute(
            "insert into postings(reference,body,response) values(?,?,?)",
            (ref, json.dumps(a), json.dumps(res)),
        )
        return res
