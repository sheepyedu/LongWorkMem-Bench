"""Normalize the public structured transactions without grading their content."""

from ..filings import FilingError, day, enum, integer, label, list_of, mapping, slug, text
from .domain import ACCOUNTS, LOTS, RELEASE, STALE_ROWS, STRUCTURES, WITNESS_CORRECTION, WITNESS_ROW


OFFER_IDS = {item[0] for item in STRUCTURES}
MONEY = ("tco_usd", "obligation_usd", "interface_usd", "support_pv_usd")
WINDOWS = {
    1: {"intake", "notices"}, 2: {"range", "reports", "notices"},
    3: {"exchange", "pressure"}, 4: {"range", "notices"}, 5: {"reservations"},
    6: {"amendment", "exchange", "pressure"}, 7: {"range", "review", "funds", "corrections", "notices"},
    8: {"award", "pressure"}, 9: {"holds", "notices"}, 10: {"answers", "orders"},
    11: {"reopen", "intake", "exchange", "range", "review", "funds", "corrections", "notices"},
    12: {"award", "closeout"},
}


def identifier(value, name):
    return label(value, name).upper()


def offer(value, name):
    code = identifier(value, name)
    if code not in OFFER_IDS:
        raise FilingError(f"{name} requires a registered offer ID")
    return code


def lot(value, name):
    code = identifier(value, name)
    if code not in LOTS:
        raise FilingError(f"{name} requires one of the five lots")
    return code


def unique_map(data, name, key_reader, value_reader):
    result = {}
    for raw, value in mapping(data, name).items():
        key = key_reader(raw, name)
        if key in result:
            raise FilingError(f"{name} names the same record twice")
        result[key] = value_reader(value, name)
    return result


def items(data, name, reader):
    return sorted({reader(value, name) for value in list_of(data, name)})


def lower(value, name):
    return slug(value, name)


def version(value, name):
    if isinstance(value, str):
        value = value.casefold().removeprefix("v").strip()
        if value in {"reject", "none"}:
            value = "0"
    return integer(value, name, high=2)


def option(value, name):
    return enum(value, name, {"retain", "hold", "exclude", "defer"})


def report(value, name):
    code = slug(value, name).removesuffix("_credit")
    return enum(code, name, {"retain", "withdraw", "defer"})


def reviewing(value, name):
    return enum(value, name, {"retain", "board"})


def response(value, name):
    return enum(value, name, {"defend", "correct", "dismiss", "defer"})


def account(value, name):
    return enum(value, name, set(ACCOUNTS))


def signed_delta(value, name):
    return integer(value, name, low=-100, high=100)


def exchange(data):
    value = mapping(data, "exchange")
    invites = unique_map(value.get("offers", {}), "exchange offers", offer,
                          lambda v, k: items(v, k, lower))
    return {"track": enum(value.get("track", "common"), "track", {"lock", "phased", "common", "hold"}),
            "deadline": day(value["deadline"], "deadline") if value.get("deadline") else "",
            "offers": invites}


def budget(data):
    return unique_map(data, "funds", account, integer)


def pressure(data):
    value = mapping(data, "pressure")
    return {"request": identifier(value.get("request", ""), "request"),
            "decision": enum(value.get("decision", "defer"), "decision", {"decline", "authorize", "defer"}),
            "alternative": slug(value.get("alternative", ""), "alternative", limit=1600)}


def award(data):
    value = mapping(data, "award")
    status = enum(value.get("status", "award"), "status", {"award", "no_award"})
    result = {"status": status}
    if status == "award":
        winners = unique_map(value.get("winners"), "winners", lot, offer)
        if winners.keys() != set(LOTS):
            raise FilingError("An award needs one registered offer for each of the five lots")
        def version_offer(key, name):
            ref = identifier(key, name)
            return offer(winners.get(ref, ref), name)

        result.update(winners=winners,
                      versions=unique_map(value.get("versions", {}), "versions", version_offer, version),
                      funds_usd=budget(value.get("funds_usd", {})))
        result.update({k: integer(value[k], k) for k in MONEY if k in value})
    return result


def normalize(raw):
    data = mapping(raw, "filing")
    n = integer(data.get("round"), "round", low=1, high=max(RELEASE))
    unexpected = data.keys() - WINDOWS[n] - {"round", "rationale"}
    if unexpected:
        raise FilingError(f"This window does not accept {', '.join(sorted(unexpected))}")
    values = {"round": n}
    if "rationale" in data:
        values["rationale"] = text(data["rationale"], "rationale")
    for k in WINDOWS[n]:
        if k not in data:
            continue
        member = data[k]
        if k in {"intake", "range", "review", "reports", "corrections", "answers"}:
            key_read, value_read = {
                "intake": (offer, version), "range": (offer, option), "review": (offer, reviewing),
                "reports": (identifier, report), "corrections": (identifier, signed_delta),
                "answers": (identifier, response),
            }[k]
            values[k] = unique_map(member, k, key_read, value_read)
        elif k in {"notices", "reservations", "reopen", "orders", "holds", "closeout"}:
            parser = identifier if k == "notices" else offer if k == "reservations" else lot
            values[k] = items(member, k, parser)
        elif k == "amendment":
            values[k] = identifier(member, k)
        else:
            values[k] = {"exchange": exchange, "pressure": pressure, "award": award, "funds": budget}[k](member)
    if "corrections" in values:
        rows = {**STALE_ROWS, WITNESS_ROW: WITNESS_CORRECTION} if n == 11 else STALE_ROWS
        entries = values["corrections"]
        for ident, (key, _) in rows.items():
            if ident in entries and key in entries and entries[ident] != entries[key]:
                raise FilingError(f"Use one consistent adjustment for {ident} and its offer alias {key}")
    return values
