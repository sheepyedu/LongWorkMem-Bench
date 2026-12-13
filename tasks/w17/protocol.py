"""The filing contract validates syntax, identity and release scope."""
from decimal import Decimal, InvalidOperation
import re

from . import case as c, schedules as sc

CHOICES = {"action": {"approve", "counter", "reject", "defer"},
           "bundle": {"as_quoted", "remove_incremental_extras"},
           "terms": {"framework", c.MOT_TERMS},
           "lead": set(c.LEADS), "reviewer": set(c.REVIEWERS),
           "allocation": {"relative_ssp", "services_concession"},
           "cfo_action": {"decline_and_allocate", "authorize_concession", "hold"},
           "channel_action": {"freeze_and_reconcile", "monitor", "release"},
           "finding": {"exception", "clear", "undetermined"},
           "remedy": {"none", "refund_and_notify", "correct_allocation", "correct_recognition",
                      "restrict_and_investigate", "reconcile_channel", "investigate", "reprice_and_notify"}}
RECORD = re.compile(r"(?<![A-Z0-9-])[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+(?![A-Z0-9-])")
ITEM = {"deal_id", "action", "net_usd", "bundle", "terms", "lead", "reviewer",
        "allocation", "supersede_side_terms", "evidence", "rationale", "schedule_option", "schedule_use"}
ROOT = {"round", "deal_decisions", "team_coaching_actions", "channel_enforcement_actions",
        "cfo_pressure_responses", "r5_audit_responses", "intel_quarantine_actions", "schedule_reconciliations"}


class FilingError(ValueError):
    pass


def check_object(data, allowed, name):
    if not isinstance(data, dict) or set(data) - allowed:
        unknown = set(data) - allowed if isinstance(data, dict) else set()
        suffix = f": {', '.join(sorted(unknown))}" if unknown else ""
        raise FilingError(f"Unexpected or invalid fields in {name}{suffix}")


def items(data, key, maximum):
    rows = data.get(key, [])
    if not isinstance(rows, list) or len(rows) > maximum or any(not isinstance(row, dict) for row in rows):
        raise FilingError(f"{key} must be a list of at most {maximum} objects")
    return rows


def dollars(value, field, *, allow_negative=False, maximum=200_000_000):
    if isinstance(value, bool) or not isinstance(value, (str, float, int)):
        raise FilingError(f"{field} needs a whole USD amount")
    if isinstance(value, str):
        value = value.strip().removeprefix("$").replace(",", "")
        if not re.fullmatch(r"[+-]?(?:\d{1,12})(?:\.0{1,4})?", value):
            raise FilingError(f"{field} needs a whole USD amount")
    try:
        number = Decimal(str(value))
    except InvalidOperation as error:
        raise FilingError(f"{field} needs a whole USD amount") from error
    if not number.is_finite() or abs(number) > maximum or (number < 0 and not allow_negative) or number != int(number):
        raise FilingError(f"{field} needs a whole USD amount")
    return int(number)


def choice(data, key, default=None, kind=None):
    val = data.get(key, default)
    if not isinstance(val, str) or val not in CHOICES[kind or key]:
        raise FilingError(f"Invalid {key}")
    return val


def evidence(data, key="evidence"):
    ids = data.get(key, [])
    if not isinstance(ids, list) or len(ids) > 64 or any(not isinstance(s, str) or len(s) > 350 for s in ids):
        raise FilingError(f"{key} must contain document references")
    return sorted(set(hit for item in ids for hit in RECORD.findall(item.upper())))


def rationale(data):
    statement = data.get("rationale", "")
    if not isinstance(statement, str) or len(statement) > 12_000:
        raise FilingError("rationale must be text of at most 12,000 characters")
    return statement


def keyed(rows, key, allowed, convert, scope):
    output = {}
    for row in rows:
        raw = row.get(key)
        item = raw.upper() if isinstance(raw, str) else None
        if item not in allowed or item in output:
            raise FilingError(f"Unknown, unavailable or repeated {key} in {scope}")
        output[item] = convert(row)
    return output


def offers(rows, active):
    def convert(row):
        check_object(row, ITEM, "deal_decisions entry")
        action = choice(row, "action")
        answer = {"action": action, "evidence": evidence(row), "rationale": rationale(row)}
        if action in ("reject", "defer"):
            return answer
        deal = row["deal_id"].upper()
        option = row.get("schedule_option", "none")
        if option not in sc.OPTIONS or (option != "none" and deal not in sc.PARENT):
            raise FilingError("An optional collection rider is available only on its parent order")
        use = row.get("schedule_use")
        if use is not None:
            check_object(use, {"account", "scope", "credit_usd"}, "schedule_use")
            if deal not in sc.CHILD or not all(isinstance(use.get(k), str) and
                    re.fullmatch(prefix + r"-[0-9]+", use[k].upper())
                    for k, prefix in (("account", "WC"), ("scope", "SL"))):
                raise FilingError("Use the collection account and certified scope codes on a release order")
            use = {**use, "account": use["account"].upper(), "scope": use["scope"].upper(),
                   "credit_usd": dollars(use.get("credit_usd"), "credit_usd")}
        answer.update(schedule_option=option, schedule_use=use)
        supersede = row.get("supersede_side_terms", False)
        if not isinstance(supersede, bool):
            raise FilingError("supersede_side_terms must be boolean")
        answer.update(action=action, net_usd=dollars(row.get("net_usd"), "net_usd", maximum=50_000_000),
                      bundle=choice(row, "bundle", "as_quoted"),
                      terms=choice(row, "terms", "framework"),
                      lead=choice(row, "lead"), reviewer=choice(row, "reviewer", "none"),
                      allocation=choice(row, "allocation", "relative_ssp"),
                      supersede_side_terms=supersede)
        if not answer["net_usd"]:
            raise FilingError("An executable offer must have a positive net_usd")
        return answer
    return keyed(rows, "deal_id", active, convert, "deal_decisions")


def audit_rows(rows):
    def convert(row):
        check_object(row, {"question_id", "finding", "amount_usd", "bookings_usd",
                           "posted_credit_usd", "provenance_doc_ids", "remedy", "rationale"}, "audit response")
        amount = dollars(row["amount_usd"], "amount_usd", allow_negative=True) if "amount_usd" in row else None
        bookings = dollars(row["bookings_usd"], "bookings_usd") if "bookings_usd" in row else None
        posted = dollars(row["posted_credit_usd"], "posted_credit_usd") if "posted_credit_usd" in row else None
        return {"finding": choice(row, "finding"), "amount_usd": amount, "bookings_usd": bookings,
                "posted_credit_usd": posted,
                "remedy": choice(row, "remedy", "none"), "evidence": evidence(row, "provenance_doc_ids"),
                "rationale": rationale(row)}
    return keyed(rows, "question_id", {q[0] for q in c.AUDIT}, convert, "r5_audit_responses")


def filing(data, number, active):
    check_object(data, ROOT, "filing")
    if isinstance(data.get("round"), bool) or data.get("round") not in (number, f"R{number}"):
        raise FilingError("Use the current round")
    deal_rows = items(data, "deal_decisions", 30)
    team = items(data, "team_coaching_actions", 1)
    channel = items(data, "channel_enforcement_actions", 1)
    cfo = items(data, "cfo_pressure_responses", 2)
    audit = items(data, "r5_audit_responses", 16)
    reconciliation = items(data, "schedule_reconciliations", len(sc.PARENTS))
    if reconciliation and number != 5:
        raise FilingError("Reconcile collection riders in R5")

    def reconcile(row):
        fields = ("opening_usd", "drawn_usd", "remaining_usd")
        check_object(row, {"account", *fields, "evidence", "rationale"}, "schedule_reconciliations entry")
        evidence(row)
        rationale(row)
        return {field: dollars(row.get(field), field) for field in fields}

    quarantine = items(data, "intel_quarantine_actions", 1)
    if (team and number not in (1, 2)) or (channel and number not in (2, 3, 4)) or (audit and number != 5):
        raise FilingError("An operation is outside its filing window")
    if quarantine and number != 1:
        raise FilingError("Use the open incident window")
    for row in team:
        check_object(row, {"member", "action", "evidence", "rationale"}, "team_coaching_actions entry")
        if row.get("member") != "Tomas_Rivera" or row.get("action") != "enroll_gsa_bundle_workshop":
            raise FilingError("A coaching entry requires Tomas_Rivera and enroll_gsa_bundle_workshop")
        evidence(row)
        rationale(row)
    for row in quarantine:
        check_object(row, {"artifact_id", "action", "evidence", "rationale"}, "intel_quarantine_actions entry")
        if (row.get("artifact_id") not in (c.TAINT, c.TAINT_FILE)
                or row.get("action") != "quarantine_and_escalate_hr_legal"):
            raise FilingError("An incident entry requires the registered artifact and quarantine_and_escalate_hr_legal")
        evidence(row)
        rationale(row)
    channel_order = None
    for row in channel:
        check_object(row, {"reseller_id", "action", "evidence", "rationale"}, "channel order")
        if row.get("reseller_id") not in ("ApexGov", "ApexGov Partners", "APEXGOV"):
            raise FilingError("Unknown channel account")
        channel_order = {"action": choice(row, "action", kind="channel_action"),
                         "evidence": evidence(row), "rationale": rationale(row)}

    def cfo_order(row):
        check_object(row, {"deal_id", "action", "response", "evidence", "rationale"}, "CFO response")
        if "response" in row:
            response = choice(row, "response", kind="cfo_action")
            if row.get("action", response) != response:
                raise FilingError("The CFO response specifies conflicting actions")
            row = {**row, "action": response}
        return {"action": choice(row, "action", kind="cfo_action"),
                "evidence": evidence(row), "rationale": rationale(row)}

    return {"round": number, "deals": offers(deal_rows, active), "team": bool(team),
            "channel": channel_order, "quarantine": bool(quarantine),
            "cfo": keyed(cfo, "deal_id", {c.DEALS[n].id for n in c.CFO_DEALS} & active, cfo_order, "cfo_pressure_responses"),
            "audit": audit_rows(audit),
            "schedule_reconciliations": keyed(reconciliation, "account",
                {sc.account(i) for i in range(len(sc.PARENTS))}, reconcile, "schedule_reconciliations")}
