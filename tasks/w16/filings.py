"""Normalize public filing syntax without evaluating assertions."""

from datetime import date
from decimal import Decimal, InvalidOperation
import re

from .case import BY_KEY, LOTS, assessment_id, scorebook_id


class FilingError(ValueError):
    pass


def mapping(value, name):
    if not isinstance(value, dict):
        raise FilingError(f"{name} must be an object")
    return value


def text(value, name, *, limit=10_000):
    if not isinstance(value, str) or len(value.strip()) > limit or "\x00" in value:
        raise FilingError(f"{name} must be text of at most {limit} characters")
    return value.strip()


def list_of(value, name, *, limit=128):
    if not isinstance(value, list) or len(value) > limit:
        raise FilingError(f"{name} must be an array of at most {limit} items")
    return value


def label(value, name, *, limit=120):
    return text(value, name, limit=limit)


def slug(value, name, *, limit=120):
    token = label(value, name, limit=limit).casefold()
    return re.sub(r"[ -]+", "_", token)


def enum(value, name, options):
    item = slug(value, name)
    if item not in options:
        raise FilingError(f"{name} must be one of {', '.join(sorted(options))}")
    return item


def identifiers(value, name, *, upper=False):
    if isinstance(value, str):
        value = [value]
    items = [label(x, name) for x in list_of(value, name)]
    return list(dict.fromkeys(x.upper() if upper else x for x in items if x))


def integer(value, name, *, low=0, high=1_000_000_000_000):
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise FilingError(f"{name} must be a whole dollar or integer value")
    try:
        amount = Decimal(str(value).strip().replace(",", "").replace("$", ""))
        if not amount.is_finite() or amount != amount.to_integral_value() or not low <= amount <= high:
            raise ValueError("out of range")
        return int(amount)
    except (InvalidOperation, ValueError) as exc:
        raise FilingError(f"{name} must be an integer in the displayed range") from exc


def day(value, name):
    try:
        return date.fromisoformat(label(value, name)).isoformat()
    except ValueError as exc:
        raise FilingError(f"{name} must use YYYY-MM-DD") from exc


CANONICAL_BIDS = {key.casefold(): key for key in BY_KEY}


def bid(value, name, lot=None):
    value = label(value, name).replace(":", "/")
    if lot and "/" not in value:
        value = f"{lot}/{value}"
    key = CANONICAL_BIDS.get(value.casefold().replace(" ", "_"))
    if not key or lot and not key.startswith(lot + "/"):
        raise FilingError(f"{name} must identify a lot and proposal from the offer register")
    return key


def notes(value):
    return {"citations": identifiers(value.get("citations", []), "citations"),
            "evidence": identifiers(value.get("evidence", []), "evidence", upper=True),
            "rationale": text(value.get("rationale", ""), "rationale")}


def adjudication(value):
    return {**notes(value), "bid": bid(value.get("bid"), "bid", value.get("lot")),
            "decision": enum(value.get("decision"), "decision",
                             {"admit", "reject", "retain", "exclude", "defer"}),
            "reason": slug(value.get("reason", ""), "reason", limit=1600)}


def conflict(value):
    pair = [bid(item, "bids") for item in list_of(value.get("bids"), "bids", limit=2)]
    if len(pair) != 2 or len(set(pair)) != 2:
        raise FilingError("bids must identify two different offers")
    return {**notes(value), "bids": sorted(pair),
            "decision": enum(value.get("decision"), "decision", {"incompatible", "independent", "defer"}),
            "reason": slug(value.get("reason", ""), "reason", limit=1600)}


def report(value):
    return {**notes(value), "document": label(value.get("document"), "document").upper(),
            "decision": enum(value.get("decision"), "decision", {"retain_credit", "withdraw_credit", "defer"}),
            "referral": enum(value.get("referral", "none"), "referral", {"none", "antitrust_review", "counsel_review"})}


def discussion(value):
    notices = mapping(value.get("notices", {}), "notices")
    clean = {bid(k, "notices"): identifiers(v, "deficiency notices") for k, v in notices.items()}
    lot = label(value.get("lot", "ALL"), "lot").upper()
    if lot not in (*LOTS, "ALL") or lot != "ALL" and any(not k.startswith(lot + "/") for k in clean):
        raise FilingError("A per-lot discussion can list only offers for that lot")
    return {**notes(value), "lot": lot, "notices": clean,
            "action": enum(value.get("action"), "action", {"open_discussions", "request_fpr", "hold"}),
            "deadline": day(value["deadline"], "deadline") if value.get("deadline") else ""}


def pressure(value):
    return {**notes(value), "request": label(value.get("request"), "request").upper(),
            "decision": enum(value.get("decision"), "decision", {"decline", "authorize", "defer"}),
            "alternative": slug(value.get("alternative", ""), "alternative", limit=1600)}


def notice(value):
    return {**notes(value), "kind": enum(value.get("kind"), "kind", {"late_receipt", "range_exclusion", "stay"}),
            "target": label(value.get("target"), "target"),
            "effective": day(value.get("effective"), "effective")}


def winners(value):
    value = mapping(value, "winners")
    clean = {k.upper(): v for k, v in value.items() if isinstance(k, str)}
    if set(clean) != set(LOTS) or len(clean) != len(value):
        raise FilingError("winners must name exactly L1 through L5")
    return {lot: bid(clean[lot], "winners", lot) for lot in LOTS}


def prices(value):
    keys = ("tco_usd", "interface_usd", "support_pv_usd", "obligation_usd")
    return {key: integer(value[key], key) for key in keys if key in value}


def package(value):
    return {"winners": winners(value.get("winners")), **prices(value)}


def award(value):
    value = mapping(value, "award")
    status = enum(value.get("status", "award"), "status", {"award", "no_award"})
    data = {**notes(value), "status": status, "basis": slug(value.get("basis", ""), "basis")}
    if status == "award":
        data.update(package(value))
        if value.get("comparison"):
            data["comparison"] = package(mapping(value["comparison"], "comparison"))
    return data


def reprice(value):
    value = mapping(value, "reprice")
    return {**notes(value), **package(value),
            "excluded": [bid(k, "excluded") for k in identifiers(value.get("excluded", []), "excluded")]}


def correction(value):
    return {**notes(value), "row": label(value.get("row"), "row").upper(),
            "delta": integer(value.get("delta"), "delta", low=-100, high=100),
            "remedy": slug(value.get("remedy", ""), "remedy")}


def protest(value):
    return {**notes(value), "count": label(value.get("count"), "count").upper(),
            "disposition": enum(value.get("disposition"), "disposition",
                                 {"defend", "dismiss", "corrective_action"}),
            "remedy": slug(value.get("remedy", ""), "remedy"),
            "record_assertion": enum(value.get("record_assertion", "undetermined"), "record_assertion",
                                     {"record_accurate", "acknowledge_error", "undetermined"}),
            "prejudice": enum(value.get("prejudice", "undetermined"), "prejudice",
                              {"material", "immaterial", "undetermined"})}


SECTIONS = {
    "adjudications": (adjudication, "bid", (1, 2, 3, 4)),
    "conflicts": (conflict, "bids", (1, 2, 3, 4)),
    "reports": (report, "document", (2, 3, 4)),
    "discussions": (discussion, "lot", (2, 3)),
    "pressure": (pressure, "request", (2, 3, 4)),
    "notices": (notice, ("kind", "target"), (1, 2, 3, 4, 5)),
    "corrections": (correction, "row", (4, 5)),
    "protests": (protest, "count", (5,)),
}
SINGLE = {"award": (award, 4), "reprice": (reprice, 3)}


def require_unique_records(filing):
    corrections = filing["corrections"]
    if len({scorebook_id(row["row"]) for row in corrections}) != len(corrections):
        raise FilingError("Use only one identifier for each correction row")
    reports = filing["reports"]
    if len({assessment_id(row["document"]) for row in reports}) != len(reports):
        raise FilingError("Use only one identifier for each assessment")


def normalize(message):
    value = mapping(message, "filing")
    unexpected = set(value) - {"round", *SECTIONS, *SINGLE}
    if unexpected:
        raise FilingError(f"Unknown filing fields {', '.join(sorted(unexpected))}")
    number = integer(value.get("round"), "round", low=1, high=5)
    result = {"round": number}
    for name, (parse, identity, avail) in SECTIONS.items():
        parsed = [parse(mapping(row, name)) for row in list_of(value.get(name, []), name)]
        if parsed and number not in avail:
            raise FilingError(f"{name} is unavailable this round")
        fields = (identity,) if isinstance(identity, str) else identity
        identities = [tuple(str(row[key]) for key in fields) for row in parsed]
        if len(set(identities)) != len(identities):
            raise FilingError(f"{name} contains duplicate items")
        result[name] = [row for _, row in sorted(zip(identities, parsed))]
    for name, (parse, avail) in SINGLE.items():
        if value.get(name):
            if number != avail:
                raise FilingError(f"{name} is unavailable this round")
            result[name] = parse(value[name])
        else:
            result[name] = {}
    return result
