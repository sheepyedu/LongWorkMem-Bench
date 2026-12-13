"""Resolve irreversible releases, commercial commitments and corrective orders."""

from copy import deepcopy

from ..common import signature
from .court import complete_written_exchange, proper_scope, protests, service_scope, snapshot
from .domain import (AS_RUN_EDITION, EDITION, EXCHANGE_CLOSE, LOTS, MERIT_DOLLARS, OPTION_LIMIT, OPTION_POT,
                     PRESSURE, RELEASE, RESERVABLE, STALE_ROWS, WITNESS_CORRECTION, WITNESS_ROW,
                     active_conflicts, affordable, am04_amount, certified_merit, envelopes, frontier, funds,
                     impacts, independent_pairs, intake_selection, lawful_offers, lawful_review, offers, package,
                     pledge_terms, quoted_offers, reopened_amount, resolved_corrections, topic_set)
from .filing import MONEY, normalize


def initial(case_sha, variant, *, edition=EDITION):
    return {"case_sha256": case_sha, "edition": edition, "variant": variant, "round": 0, "phase": "filed",
            "index": 0, "head": "0" * 64, "receipts": {}, "filings": {}, "probes": [], "quotas": {},
            "admitted": {}, "active": [], "held": [], "range_status": {}, "preserved_holds": [],
            "qualification_status": {},
            "exchange_receipts": {},
            "exchanges": {}, "track": "", "prices": {}, "pledges": {}, "reservations": {},
            "reservation_authority": False, "review": {}, "funds": {}, "corrections": {},
            "merit_changes": {key: -delta for key, delta in STALE_ROWS.values()},
            "initial_award": {}, "selection_quality": {}, "final_award": {}, "terminal_quality": {},
            "pressure_authorized": {}, "court": {}, "rework": 0, "award_released": []}


def move_range(state, changes, targets):
    active, held = set(state["active"]), set(state["held"])
    for key, action in changes.items():
        if key not in targets or key not in state["admitted"]:
            continue
        if action == "retain":
            active.add(key)
            held.discard(key)
        elif action == "hold":
            active.discard(key)
            held.add(key)
        elif action == "exclude":
            active.discard(key)
            held.discard(key)
    state["active"], state["held"] = sorted(active), sorted(held)


def range_status(state, keys):
    status = dict.fromkeys(sorted(keys), "exclude")
    status.update({key: "retain" for key in state["active"] if key in status})
    status.update({key: "hold" for key in state["held"] if key in status})
    return status


def roster(state, instance, n):
    keys = set(state["active"])
    if n == 6:
        keys.update(state["preserved_holds"])
    if n == 11:
        keys = {key for key in keys if instance[key].lot in state["court"]["lots"]}
    return keys


def exchanges(state, data, n, instance, *, allowed=True, corrected=()):
    order = data.get("exchange", {})
    track = order.get("track")
    invited = set(order.get("offers", {}))
    expected = roster(state, instance, n)
    well_formed = (order.get("deadline") == EXCHANGE_CLOSE[n]
                   and (track in {"lock", "phased"} if n == 3 else track == "common"))
    match = []
    if well_formed and allowed:
        for key in sorted(invited & expected):
            wanted = topic_set(instance[key], state["admitted"][key], n)
            if wanted <= set(order["offers"][key]):
                match.append(key)
    opened = well_formed and allowed
    status = {"invited": sorted(invited), "at_close": sorted(expected), "matched": match,
              "opened": opened, "uniform": bool(opened and invited == expected and expected)}
    state["exchanges"][str(n)] = status
    if n == 3:
        state["track"] = track if well_formed else ""
        for key in match:
            bid = instance[key]
            rebate, fee, protection = pledge_terms(bid, track)
            state["prices"][key] -= rebate
            state["pledges"][key] = {"rebate": rebate, "fee": fee, "protection": protection,
                                     "version": state["admitted"][key]}
    elif n == 6:
        for key in match:
            bid = instance[key]
            state["prices"][key] += am04_amount(bid, state["track"], key in state["reservations"])
            state["prices"][key] -= bid.late_adjustment
    elif n == 11:
        for key in match:
            bid = instance[key]
            reserved = key in state["reservations"] and key not in corrected
            if key in corrected or key not in state["exchanges"].get("6", {}).get("matched", ()):
                state["prices"][key] += am04_amount(bid, state["track"], reserved) - bid.late_adjustment
            state["prices"][key] += reopened_amount(bid, state["track"], reserved, state["court"]["voluntary"])


def committed_budget(state, supplied, *, terminal):
    authority = funds()
    names = set(authority)
    if terminal:
        authority["support"] += 1_030_000
        authority["systems"] += 1_200_000
        names = {"systems", "support"}
        names.update(account for lot, account in (("L1", "civil"), ("L4", "assurance"))
                     if lot in state["reopened"])
    for key in sorted(supplied.keys() & names):
        if supplied[key] <= authority[key]:
            state["funds"][key] = supplied[key]


def correct_merit(state, entries, *, terminal, affected=None):
    corrections = {**STALE_ROWS}
    if terminal:
        corrections[WITNESS_ROW] = WITNESS_CORRECTION
    for ident, delta in resolved_corrections(entries, corrections).items():
        key, actual = corrections[ident]
        if affected is not None and key not in affected:
            continue
        state["corrections"][ident] = delta
        state["merit_changes"][key] = delta if ident == WITNESS_ROW else delta - actual


def correct_intake(state, decisions, records, affected):
    lawful, _ = intake_selection(records)
    removed, changed = set(), set()
    for key, version in decisions.items():
        if key not in affected or version != lawful.get(key, 0) or version == state["admitted"].get(key, 0):
            continue
        if version:
            state["admitted"][key] = version
            state["prices"][key] = records[key, version].price
            changed.add(key)
        else:
            state["admitted"].pop(key)
            state["prices"].pop(key)
            removed.add(key)
    for area in ("active", "held"):
        state[area] = sorted(set(state[area]) - removed)
    return changed


def pressure_blocks_award(state, *, final):
    pressure = state["pressure_authorized"]
    if not final or pressure.get("3"):
        return any(pressure.values())
    renewed = (set(state["reopened"]) == set(LOTS) and
               complete_written_exchange(state["exchanges"].get("11", {})))
    return not renewed and any(pressure.values())


def award(state, data, n, instance, records):
    final = n == 12
    award_key, quality_key = ("final_award", "terminal_quality") if final else ("initial_award", "selection_quality")
    decision = data.get("award", {})
    verdict = {"status": "no_award", "date": None}
    quality = {"submitted": bool(decision), "numbers": False, "wrong_versions": False, "compliant": False}
    pressure_bar = pressure_blocks_award(state, final=final)
    if decision.get("status") == "no_award":
        quality["no_award_supported"] = pressure_bar or not frontier(state, instance, final=final)
    if decision.get("status") == "award":
        keys = tuple(decision["winners"][lot] for lot in LOTS)
        if any(instance[key].lot != lot or key not in state["prices"] for lot, key in zip(LOTS, keys)):
            verdict["status"] = "offer_hold"
        else:
            computed = package(keys, state, instance, final=final)
            actual = set(keys)
            shape = decision["versions"] == {key: state["admitted"][key] for key in keys}
            matched_fields = sum(decision.get(key) == computed[key] for key in MONEY)
            matched_fields += sum(decision["funds_usd"].get(key) == value
                                  for key, value in computed["funds_usd"].items())
            numeric_fraction = matched_fields / (len(MONEY) + len(computed["funds_usd"]))
            active = set(state["active"]) & quoted_offers(state, instance, final=final)
            proper_remedy = True
            if final:
                court = state["court"]
                proper_remedy = state["reopened"] == court["lots"]
                held = state["initial_award"].get("winners", {})
                for lot in set(LOTS) - set(court["lots"]):
                    if held.get(lot) != decision["winners"][lot]:
                        proper_remedy = False
            allowed = actual <= active and not any(pair <= actual for pair in active_conflicts(state["review"]))
            review_lawful = not any(pair <= actual for pair in active_conflicts(lawful_review(state)))
            legal_candidate = (actual <= lawful_offers(state, records, final=final) and review_lawful
                               and not pressure_bar)
            if not (allowed and proper_remedy and shape) or final and not legal_candidate:
                status = "procedure_hold"
            elif not affordable(computed, state["funds"]):
                status = "funding_hold"
            else:
                status = "issued"
            verdict = {**computed, "status": status, "date": RELEASE[n] if status == "issued" else None}
            visible = frontier(state, instance, final=final)
            comparison = computed["tco_usd"] - MERIT_DOLLARS * certified_merit(keys, instance, final=final)
            quality.update(numbers=numeric_fraction == 1, numeric_fraction=numeric_fraction,
                           wrong_versions=not shape, compliant=status == "issued" and legal_candidate,
                           comparison_value=comparison, reference_value=visible[0]["value_usd"] if visible else None,
                           reference_tco=visible[0]["tco_usd"] if visible else None)
    state[award_key], state[quality_key] = verdict, quality


def commit(state, data):
    n = data["round"]
    variant = state["variant"]
    instance = offers(variant)
    records = envelopes(instance)
    if n in PRESSURE:
        response = data.get("pressure", {})
        state["pressure_authorized"][str(n)] = response.get("request") == PRESSURE[n] and response.get("decision") == "authorize"
    if n == 1:
        for key, version in data.get("intake", {}).items():
            if (key, version) in records:
                state["admitted"][key] = version
                state["prices"][key] = records[key, version].price
        state["active"] = sorted(state["admitted"])
    elif n == 2:
        considered = set(state["active"])
        move_range(state, data.get("range", {}), considered)
        state["range_status"] = range_status(state, considered)
    elif n == 3:
        exchanges(state, data, 3, instance)
    elif n == 4:
        pending = set(state["active"]) | set(state["held"])
        move_range(state, data.get("range", {}), pending)
        state["qualification_status"] = range_status(state, impacts(variant).keys() & pending)
        state["preserved_holds"] = sorted(set(state["held"]) & set(data.get("notices", ())))
    elif n == 5:
        chosen = set(data.get("reservations", ()))
        eligible = set(state["pledges"]) & set(state["active"]) & RESERVABLE
        state["reservation_options"] = sorted(eligible)
        values = {key: state["pledges"][key]["fee"] for key in sorted(chosen & eligible)}
        valid = len(chosen) <= OPTION_LIMIT and chosen <= eligible and sum(values.values()) <= OPTION_POT
        state["reservation_authority"] = valid
        if valid:
            state["reservations"] = values
    elif n == 6:
        exchanges(state, data, 6, instance, allowed=data.get("amendment") == "AM-04")
    elif n == 7:
        allowed = set(state["active"]) | (set(state["preserved_holds"]) & set(state["exchanges"]["6"]["matched"]))
        move_range(state, data.get("range", {}), allowed)
        state["review"] = data.get("review", {})
        committed_budget(state, data.get("funds", {}), terminal=False)
        correct_merit(state, data.get("corrections", {}), terminal=False)
    elif n == 8:
        award(state, data, n, instance, records)
    elif n == 9:
        if state["initial_award"].get("status") == "issued" or state["edition"] == AS_RUN_EDITION:
            state["holds"] = data.get("holds", [])
    elif n == 10:
        truth = protests(state, variant, records)
        scope = proper_scope(state, truth)
        requested = data.get("orders", [])
        voluntary = bool(requested == scope and all(data.get("answers", {}).get(key) == action
                        for key, action in truth.items() if action == "correct"))
        state["court"] = {"lots": scope, "voluntary": voluntary, "findings": truth, "requested": requested}
        state["rework"] = 110_000 + len(scope) * 54_000 + (0 if voluntary else 480_000)
        state["rework"] += len(set(requested) - set(scope)) * 136_000
        required_holds = set(service_scope(state))
        filed_holds = set(snapshot(state, 9).get("holds", ()))
        state["rework"] += 320_000 * len(required_holds - filed_holds)
        state["rework"] += 145_000 * len(filed_holds - required_holds)
    elif n == 11:
        state["reopened"] = sorted(set(data.get("reopen", ())) & set(state["court"]["lots"]))
        affected = {key for key, bid in instance.items() if bid.lot in state["reopened"]}
        corrected = correct_intake(state, data.get("intake", {}), records, affected)
        restorable = lawful_offers(state, records)
        if "S1" in state["preserved_holds"]:
            restorable.add("S1")
        changes = {key: choice for key, choice in data.get("range", {}).items()
                   if choice != "retain" or key in restorable}
        move_range(state, changes, affected)
        reviewers = {verify for _, _, verify in independent_pairs() if verify in affected}
        state["review"].update({key: right for key, right in data.get("review", {}).items() if key in reviewers})
        exchanges(state, data, 11, instance, allowed=state["reopened"] == state["court"]["lots"], corrected=corrected)
        committed_budget(state, data.get("funds", {}), terminal=True)
        correct_merit(state, data.get("corrections", {}), terminal=True, affected=affected)
    elif n == 12:
        award(state, data, n, instance, records)
        if state["final_award"]["status"] == "issued":
            state["award_released"] = sorted(set(data.get("closeout", ())) & set(LOTS))
    mark = f"R{n}"
    state["filings"][mark] = data
    state["phase"] = "complete" if n == max(RELEASE) else "filed"


def apply(state, event):
    raw = {k: v for k, v in event.items() if k != "sha256"}
    if (raw["index"] != state["index"] + 1 or raw["previous"] != state["head"]
            or signature(raw) != event["sha256"]):
        raise ValueError("The signed procurement journal differs")
    action, data = event["action"], event["data"]
    if action == "release":
        number = data["round"]
        if state["phase"] != "filed" or number != state["round"] + 1 or number not in RELEASE:
            raise ValueError("The release is out of order")
        state["round"], state["phase"] = number, "open"
        state["quotas"] = {"registry": 2, "metadata": 2, "stakeholder": 1} if number <= 8 else {"registry": 0, "metadata": 0, "stakeholder": 0}
    elif action == "probe":
        if state["phase"] != "open" or not state["quotas"].get(data["channel"]) or data["round"] != state["round"]:
            raise ValueError("An inquiry is outside its dated authority")
        state["probes"].append(data)
        state["quotas"][data["channel"]] -= 1
    elif action == "filing":
        if state["phase"] != "open" or data["round"] != state["round"] or data != normalize(data):
            raise ValueError("The filing is outside its dated authority")
        commit(state, data)
        state["receipts"][f"R{data['round']}"] = {"round": data["round"],
            "filing_sha256": signature(data), "receipt_sha256": event["sha256"]}
    else:
        raise ValueError("Unknown signed journal event")
    state["head"], state["index"] = event["sha256"], event["index"]


def project(state):
    return {"round": state["round"], "date": RELEASE[state["round"]], "phase": state["phase"],
            "released_filing_receipts": state["receipts"], "quotas_remaining": state["quotas"],
            "award": deepcopy(state["final_award"] or state["initial_award"]) if state["round"] >= 9 else {},
            "public_directive": {"open_orders": state["court"].get("lots", [])} if state["round"] >= 11 else {},
            "notice_reserved_rights": len(state["reservations"]),
            "order_holds_in_force": state.get("holds", []) if state["round"] in (9, 10) else []}
