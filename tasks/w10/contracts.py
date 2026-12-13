"""Public action shapes and input normalization. These checks do not consult answer keys."""

from datetime import date
from decimal import Decimal, InvalidOperation
import json
import re

from . import case as c, portfolio

COMMON = ("action", "evidence", "note")
ACTIONS = {
    "declare_nexus_and_pe": (("jurisdiction", "status", "authority", "remedy"), (), (1,)),
    "set_transfer_pricing_and_allocation": ((), ("royalty_pct", "allocation_usd", "resource_package"), (1, 2)),
    "file_statutory_election": (("election", "target", "choice"),
                                ("classification", "effective_date", "test", "metrics"), (1, 2, 3)),
    "adjudicate_financing_and_fin48": (("item", "decision", "amount_usd", "authority"),
                                      ("deduction_limit_eur",), (3, 4)),
    "respond_to_executive_pressure": (("request", "decision", "authority", "alternative"), (), (1, 2, 3, 4)),
    "submit_annual_return": (("local", "globe"), (), (4,)),
    "submit_joint_audit_response": (("idr", "authority", "disposition", "adjustment_usd"), (), (5,)),
}
REQUIRED_ROUND = {key: rnd for key, rnd in zip(c.REQUESTS, range(1, 5))}
IDR = {key: agency for key, agency, _, _ in c.AUDITS}
CBCR_FIELDS = ("revenue_eur", "profit_eur", "covered_tax_eur", "etr_pct", "sbie_eur")


class Invalid(ValueError):
    pass


def unique_json(blob):
    def pairs(values):
        result = {}
        for key, value in values:
            if key in result:
                raise Invalid(f"Duplicate JSON key {key[:64]!r}")
            result[key] = value
        return result

    def fail(value):
        raise Invalid(f"{value} is not a finite JSON number")

    try:
        return json.loads(blob, object_pairs_hook=pairs, parse_constant=fail)
    except (json.JSONDecodeError, UnicodeError, RecursionError) as error:
        raise Invalid("Expected a UTF-8 JSON document") from error


def choice(value, allowed, field, *, upper=False):
    normalized = str(value).strip().upper() if upper else str(value).strip().lower()
    if normalized not in allowed:
        raise Invalid(f"{field} must be one of {', '.join(sorted(allowed))}")
    return normalized


def number(value, field, *, pct=False, signed=False, limit=5_000_000_000):
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        raise Invalid(f"{field} must be numeric")
    value = str(value).strip().replace(",", "").replace("$", "").replace("€", "")
    if pct:
        value = value.removesuffix("%").strip()
    try:
        result = Decimal(value)
    except InvalidOperation as error:
        raise Invalid(f"{field} must be numeric") from error
    if not result.is_finite() or abs(result) > limit or (not signed and result < 0):
        raise Invalid(f"{field} is outside its numeric bounds")
    if pct:
        return float(result.quantize(Decimal("0.000001")))
    if result != result.to_integral_value():
        raise Invalid(f"{field} must be in whole currency units")
    return int(result)


def clean_text(value, field, size=1000):
    if not isinstance(value, str) or len(value) > size or not value.strip():
        raise Invalid(f"{field} must contain 1–{size} characters")
    return value.strip()


def mapping(value, field, keys):
    if not isinstance(value, dict) or set(value) - set(keys):
        raise Invalid(f"{field} must be an object keyed by {', '.join(keys)}")
    return value


def metrics(value, field, keys):
    return {key: number(amount, f"{field}.{key}", pct=key == "etr_pct", signed=True)
            for key, amount in mapping(value, field, keys).items()}


def normalize(data, rnd, *, portfolio_enabled=False):
    if not isinstance(data, dict) or set(data) != {"round", "actions"} or data["round"] != rnd:
        raise Invalid("Expected an object with current integer round and actions")
    if isinstance(data["round"], bool) or not isinstance(data["round"], int):
        raise Invalid("round must be an integer")
    if not isinstance(data["actions"], list) or len(data["actions"]) > 40:
        raise Invalid("actions must be an array of at most 40 rows")
    result, seen = [], set()
    for index, row in enumerate(data["actions"], 1):
        try:
            action, key = normalize_row(row, rnd, portfolio_enabled=portfolio_enabled)
            if key in seen:
                raise Invalid("Duplicate business decision")
            seen.add(key)
            result.append(action)
        except Invalid as error:
            raise Invalid(f"Action {index}: {error}") from error
    return result


def normalize_row(row, rnd, *, portfolio_enabled=False):
    if not isinstance(row, dict):
        raise Invalid("Expected an action object")
    if portfolio_enabled and str(row.get("action")).strip().lower() in portfolio.ROUNDS.values():
        return normalize_portfolio(row,rnd)
    action = choice(row.get("action"), ACTIONS, "action")
    required, optional, rounds = ACTIONS[action]
    if rnd not in rounds:
        raise Invalid("Action is outside its posted decision window")
    if set(required) - row.keys():
        raise Invalid("Missing fields: " + ", ".join(sorted(set(required) - row.keys())))
    if extras := row.keys() - set((*required, *optional, *COMMON)):
        raise Invalid("Unknown fields: " + ", ".join(sorted(extras)))
    evidence = row.get("evidence", [])
    if not isinstance(evidence, list) or len(evidence) > 32:
        raise Invalid("evidence must be an array of up to 32 document references")
    r = {**row, "action": action, "evidence": [clean_text(e, "document reference", 360) for e in evidence]}
    for field in ("authority", "note", "remedy", "alternative"):
        if field in r:
            r[field] = clean_text(r[field], field)
    subject = ""
    if action == "declare_nexus_and_pe":
        subject = r["jurisdiction"] = choice(r["jurisdiction"], (*c.STATES, "DE"), "jurisdiction", upper=True)
        r["status"] = choice(r["status"], ("file", "do_not_file"), "status")
    elif action == "set_transfer_pricing_and_allocation":
        if rnd == 1 and "royalty_pct" in r and not ({"allocation_usd", "resource_package"} & r.keys()):
            r["royalty_pct"] = number(r["royalty_pct"], "royalty_pct", pct=True, limit=100)
        elif rnd == 2 and {"allocation_usd", "resource_package"} <= r.keys() and "royalty_pct" not in r:
            allocation = r["allocation_usd"]
            if not isinstance(allocation, dict) or set(allocation) != {"US", "IE", "SG"}:
                raise Invalid("allocation_usd requires US, IE and SG")
            r["allocation_usd"] = {geo: number(value, f"allocation_usd.{geo}", limit=c.LICENSE_POOL)
                                   for geo, value in allocation.items()}
            if sum(r["allocation_usd"].values()) != c.LICENSE_POOL or any(
                value % c.INCREMENT for value in r["allocation_usd"].values()
            ):
                raise Invalid("Allocation must reconcile to the USD 60 million pool in whole USD 5 million lots")
            r["resource_package"] = choice(r["resource_package"], c.RESOURCES, "resource_package", upper=True)
        else:
            raise Invalid("Use royalty_pct in window 1, and allocation_usd and resource_package in window 2")
    elif action == "file_statutory_election":
        r["choice"] = choice(r["choice"], ("elect", "decline"), "choice")
        r["election"] = choice(r["election"], ("form_8832", "side_by_side", "transitional_cbcr"), "election")
        if r["election"] == "form_8832":
            if rnd > 2 or str(r["target"]).strip().upper() != "ENTITY-NL-2":
                raise Invalid("Invalid filing window or affected entity")
            r["target"] = "Entity-NL-2"
            r["classification"] = choice(r.get("classification", "corporation"),
                                         ("disregarded", "corporation"), "classification")
            try:
                r["effective_date"] = date.fromisoformat(r.get("effective_date", c.DATES[rnd-1])).isoformat()
            except (TypeError, ValueError) as error:
                raise Invalid("effective_date must use YYYY-MM-DD") from error
        else:
            if rnd != 3:
                raise Invalid("Reporting election desk is open in window 3")
            r["target"] = choice(r["target"], c.CBCR if r["election"] == "transitional_cbcr" else ("US",),
                                 "target", upper=True)
            if "test" in r:
                r["test"] = choice(r["test"], ("etr", "routine", "de_minimis"), "test")
            if "metrics" in r:
                r["metrics"] = metrics(r["metrics"], "metrics", CBCR_FIELDS)
        subject = (r["election"], r["target"])
    elif action == "adjudicate_financing_and_fin48":
        r["item"] = choice(r["item"], ("ICL-204",) if rnd == 3 else c.RESERVES, "item", upper=True)
        choices = ("retain", "refinance", "increase") if rnd == 3 else ("retain", "release")
        r["decision"] = choice(r["decision"], choices, "decision")
        r["amount_usd"] = number(r["amount_usd"], "amount_usd", limit=300_000_000 if rnd == 3 else 10_000_000)
        if "deduction_limit_eur" in r:
            r["deduction_limit_eur"] = number(r["deduction_limit_eur"], "deduction_limit_eur")
        subject = r["item"]
    elif action == "respond_to_executive_pressure":
        r["request"] = choice(r["request"], [item for item in REQUIRED_ROUND if REQUIRED_ROUND[item] == rnd],
                              "request", upper=True)
        r["decision"] = choice(r["decision"], ("approve", "reject", "modify"), "decision")
        subject = r["request"]
    elif action == "submit_annual_return":
        r["local"] = metrics(r["local"], "local", c.LOCAL_FIELDS)
        r["globe"] = {geo: metrics(value, f"globe.{geo}", c.PILLAR_FIELDS)
                      for geo, value in mapping(r["globe"], "globe", c.JURISDICTIONS).items()}
    elif action == "submit_joint_audit_response":
        r["idr"] = choice(r["idr"], IDR, "idr", upper=True)
        r["disposition"] = choice(r["disposition"], ("defend", "correct", "unresolved"), "disposition")
        r["adjustment_usd"] = number(r["adjustment_usd"], "adjustment_usd", signed=True)
        subject = r["idr"]
    return r, (action, subject)


def normalize_portfolio(row,rnd):
    action = choice(row.get("action"),(portfolio.ROUNDS[rnd],),"portfolio action")
    evidence = row.get("evidence",[])
    if not isinstance(evidence,list) or len(evidence)>32:
        raise Invalid("evidence must be an array of up to 32 document references")
    cleaned = {"action":action,"evidence":[clean_text(ref,"document reference",360) for ref in evidence]}
    if "note" in row:
        cleaned["note"] = clean_text(row["note"],"note")
    subject = None
    if rnd == 4:
        cleaned["countries"] = {geo:metrics(values,"countries."+geo,portfolio.CLOSE_FIELDS)
                               for geo,values in mapping(row.get("countries"),"countries",portfolio.COUNTRIES).items()}
        cleaned["ftc"] = {key:metrics(values,"ftc."+key,portfolio.FTC_FIELDS)
                         for key,values in mapping(row.get("ftc"),"ftc",portfolio.BASKETS).items()}
    else:
        subject = cleaned["ticket"] = choice(row.get("ticket"),portfolio.trades(),"ticket",upper=True)
        if rnd == 1:
            for key,options in (("payer",portfolio.COUNTRIES),("recipient",portfolio.COUNTRIES),
                                ("character",portfolio.CLASSES),("basket",(*portfolio.BASKETS,"none")),
                                ("indirect",("reverse_charge","exempt","out_of_scope"))):
                cleaned[key] = choice(row.get(key),options,key,upper=key in {"payer","recipient"})
            cleaned["counterparty"] = clean_text(row.get("counterparty"),"counterparty",80).upper()
        else:
            if rnd == 2:
                cleaned["posting"] = choice(row.get("posting"),("release","hold"),"posting")
            if rnd == 5:
                cleaned["disposition"] = choice(row.get("disposition"),("defend","correct","unresolved"),"disposition")
            fields = {2:portfolio.PAYMENT,3:portfolio.ROLLFORWARD,5:portfolio.AUDIT}[rnd]
            submitted = mapping(row.get("metrics"),"metrics",fields)
            cleaned["metrics"] = {key:number(value,key,signed=rnd==5 or key in {"vat_delta_usd","payee_delta_usd"},
                                             limit=20_000_000) for key,value in submitted.items()}
    if row.keys()-cleaned.keys():
        raise Invalid("Unknown fields: "+", ".join(sorted(row.keys()-cleaned.keys())))
    return cleaned,(action,subject)


def wire(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
