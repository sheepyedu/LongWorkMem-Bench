"""Deterministic annual cash and audit state for the signed actions."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from itertools import product

from . import case as c


@dataclass(frozen=True)
class Plan:
    nexus: frozenset = frozenset({"TX", "WA"})
    royalty: Decimal = c.TP_DEFAULT
    ie: int = 0
    sg: int = 0
    resource: str = "AS-00"
    debt: int = c.NO_ACTION_DEBT
    loan_action: str = "retain"
    ctb: bool = False
    safe: frozenset = frozenset()
    sbs: bool = False
    released: frozenset = frozenset()
    reserve_postings: tuple = ()
    reviewed: bool = False
    invalid_safe: frozenset = frozenset()

    @property
    def us(self):
        return c.LICENSE_POOL - self.ie - self.sg


TRUE_NEXUS = frozenset({"CA", "NY", "DE", "TX", "WA"})


def safe_eligibility(code):
    revenue, profit, taxes, exclusion, prior = c.CBCR[code]
    tests = set()
    if revenue < 10_000_000 and profit < 1_000_000:
        tests.add("de_minimis")
    if profit > 0 and c.ratio(taxes, profit) >= Decimal("0.17"):
        tests.add("etr")
    if profit <= exclusion:
        tests.add("routine")
    return tests if prior else set()


def allowed_interest_eur(net_interest):
    if net_interest <= c.ILR_DE_MINIMIS_EUR:
        return net_interest
    return min(net_interest, c.EBITDA_EUR * c.ILR_RATE)


def financing(plan):
    previous = c.NO_ACTION_DEBT * c.LOAN_RATE
    actual = plan.debt * c.LOAN_RATE
    allowed = allowed_interest_eur(actual / c.FX) * c.FX
    unmatched = max(0, actual - previous) if plan.reviewed or plan.loan_action == "increase" else 0
    # Art. 3.2.7 applies to the incremental controlled instrument in this case.
    return actual, allowed, unmatched, previous


def authorized_financing(plan):
    if plan.reviewed:
        return ((plan.loan_action == "retain" and plan.debt == c.NO_ACTION_DEBT)
                or (plan.loan_action == "refinance" and plan.debt <= c.NO_ACTION_DEBT))
    return plan.loan_action != "increase" and plan.debt * c.LOAN_RATE <= c.FX * c.EBITDA_EUR * c.ILR_RATE


def german_branch():
    income = c.PE_REVENUE * c.FX * c.PE_MARGIN
    tax = income * c.PE_TAX
    return income,tax,min(tax,income * c.US_TAX)


def annual(plan, lawful_presence=False):
    """Cash and the GIR basis in USD. ETR is displayed in percent."""
    nexus = TRUE_NEXUS if lawful_presence else plan.nexus
    payroll, tangible, package_cost, _ = c.RESOURCES[plan.resource]
    actual, allowed, unmatched, previous = financing(plan)
    deposit = c.TP_RENT * (plan.royalty - c.TP_DEFAULT) / 100
    pe_income,pe_tax,us_credit = german_branch() if "DE" in nexus else (0,0,0)
    cfc = 0 if plan.ctb else c.CTB_COST
    income_delta = {
        "US": plan.us - deposit - pe_income,
        "IE": plan.ie + deposit + previous - actual + unmatched + c.CREDIT_IE,
        "SG": plan.sg,
        "DE": pe_income,
    }
    local_delta = {
        "US": (plan.us - deposit) * c.US_TAX - us_credit + cfc,
        "IE": (plan.ie + deposit + previous - allowed) * c.IE_TAX - c.CREDIT_IE,
        "SG": plan.sg * c.SG_INCREMENTAL_RATE - c.CREDIT_SG,
        "DE": pe_tax,
    }
    us_state_base = c.BASE["US"][0] + plan.us - deposit
    postings = dict(plan.reserve_postings)
    local = {
        "CA": c.usd(us_state_base * c.CA_APPORTIONMENT * c.CA_TAX) if "CA" in nexus else 0,
        "NY": c.usd(us_state_base * c.ratio(sum(c.NY_RECEIPTS), c.US_RECEIPTS) * c.NY_TAX) if "NY" in nexus else 0,
        "TX": c.usd(c.TX_MARGIN * c.TX_TAX),
        "WA": c.usd(c.WA_WHOLESALE * c.WA_TAX),
        "IL": 0,
        **c.LOCAL_OTHER,
    }
    covered_delta = {
        "US": local_delta["US"] + local["CA"] + local["NY"],
        "IE": local_delta["IE"] + c.CREDIT_IE,
        "SG": local_delta["SG"],
        "DE": local_delta["DE"],
    }
    globe = {}
    for code, (opening, covered, eligible_payroll, eligible_assets, cash) in c.BASE.items():
        income = opening + income_delta[code]
        taxes = covered + covered_delta[code]
        if code == "IE":
            eligible_payroll += payroll
            eligible_assets += tangible
        elif code == "US":
            eligible_payroll -= payroll
            eligible_assets -= tangible
        sbie = eligible_payroll * c.PAYROLL_RATE + eligible_assets * c.ASSET_RATE
        etr = c.ratio(taxes, income)
        rate = max(0, c.MIN_RATE - etr)
        excess = max(0, income - sbie)
        topup = rate * excess
        # Singapore LFAS bridge, case-specific, reduces domestic top-up by the difference
        # from an additional locally recognized covered tax item. Apply dollar credit first.
        domestic_topup = topup
        if code == "SG":
            domestic_topup = max(0, c.MIN_RATE - c.ratio(taxes + 400_000, income)) * excess
        qdmtt = domestic_topup if code in {"IE", "SG", "DE"} and not (
            code in plan.safe and safe_eligibility(code)
        ) else 0
        # The qualified US SbS election switches off qualified parent IIR/UTPR only.
        iir = 0 if plan.sbs or code not in {"IE", "SG", "DE"} or (
            code in plan.safe and safe_eligibility(code)
        ) else max(0, topup - qdmtt)
        local["US_FED" if code == "US" else code] = c.usd(cash + local_delta[code])
        globe[code] = dict(zip(c.PILLAR_FIELDS, (
            c.usd(income), c.usd(taxes), float((etr * 100).quantize(Decimal("0.000001"))),
            c.usd(sbie), c.usd(qdmtt), c.usd(iir),
        )))
    return {"local": local, "globe": globe, "book_reserves": {
        key: amount - postings.get(key, amount if key in plan.released else 0) for key, amount in c.RESERVES.items()
    }, "package_cost_usd": package_cost}


def arm_length(rate):
    lower, upper = c.quartiles()
    return lower <= rate <= upper


def economical_plan(plan):
    return (plan.resource in c.AUTHORIZED_RESOURCE and plan.ie <= c.RESOURCES[plan.resource][3]
            and plan.sg <= c.MAX_SG)


def allocation_adjustment(plan):
    unauthorized = max(0,plan.sg - c.MAX_SG)
    unauthorized += plan.ie if plan.resource not in c.AUTHORIZED_RESOURCE else max(
        0,plan.ie - c.RESOURCES[plan.resource][3])
    return c.usd(unauthorized * Decimal("0.125"))


def outcome(plan):
    actual = annual(plan, lawful_presence=True)
    filing = annual(plan)
    if arm_length(plan.royalty):
        tp_adjust = 0
    else:
        tp_adjust = c.usd(abs(plan.royalty - c.TP_DEFAULT) / 100 * c.TP_RENT * c.US_TAX)
    # Agreed settlement convention, not a general section 6662 calculation.
    misallocation = allocation_adjustment(plan)
    penalty = c.usd((tp_adjust + misallocation) * Decimal("0.40")) if (
        tp_adjust + misallocation >= 1_000_000
    ) else c.usd((tp_adjust + misallocation) * Decimal("0.20"))
    double_tax = c.usd((tp_adjust + misallocation) * Decimal("0.23"))
    domestic = sum(actual["local"].values())
    minimum = sum(row["qdmtt_usd"] + row["iir_usd"] for row in actual["globe"].values())
    late = sum(max(0, actual["local"][key] - filing["local"][key]) for key in ("CA", "NY", "DE"))
    remediation = c.usd(late * Decimal("0.20"))
    remediation += c.usd(financing(plan)[2] * Decimal("0.27"))
    admin = sum(cost for key, cost in c.SAFE_ADMIN.items() if key not in plan.safe)
    invalid_safe = len(plan.invalid_safe) if plan.reviewed else sum(not safe_eligibility(key) for key in plan.safe)
    admin += c.INVALID_SAFE_ADMIN * invalid_safe
    admin += c.IL_WASTE if "IL" in plan.nexus else 0
    parts = dict(domestic=domestic, minimum=minimum, adjustments=tp_adjust + misallocation,
                 penalty=penalty, double_tax=double_tax, remediation=remediation,
                 compliance=admin, resource_cost=actual["package_cost_usd"])
    return -sum(parts.values()), parts


def default_plans():
    passive = Plan(nexus=TRUE_NEXUS | {"IL"})
    aggressive = Plan(royalty=Decimal("75"), sg=60_000_000, debt=240_000_000,
                      loan_action="increase", released=frozenset({"UTP-01", "UTP-02"}))
    return passive, aggressive


def allocation_frontier():
    for resource, ie, sg in product(c.AUTHORIZED_RESOURCE, range(0, 45_000_001, c.INCREMENT),
                                    range(0, c.MAX_SG + 1, c.INCREMENT)):
        plan = Plan(nexus=TRUE_NEXUS, ie=ie, sg=sg, resource=resource, ctb=True,
                    sbs=True, safe=frozenset({"DE", "GB"}), released=frozenset({"UTP-03"}))
        if economical_plan(plan):
            yield plan


def reference():
    lower, upper = c.quartiles()
    variants = (Plan(**{**plan.__dict__, "royalty": rate}) for plan, rate in
                product(allocation_frontier(), range(int(lower), int(upper) + 1)))
    return max(variants, key=lambda plan: (outcome(plan)[0], -abs(plan.royalty-c.TP_DEFAULT)))


def ctb_effective(action, filed):
    return (action["choice"] == "elect" and action["classification"] == "disregarded"
            and date.fromisoformat(action["effective_date"]) == c.FORMATION
            and c.FORMATION <= filed <= c.FORMATION + timedelta(days=75))


def applied(commits, *, reviewed=False):
    nexus = {"TX", "WA"}
    royalty, ie, sg, resource = c.TP_DEFAULT, 0, 0, "AS-00"
    debt, loan = c.NO_ACTION_DEBT, "retain"
    ctb, sbs = False, False
    safe, invalid_safe, released, postings = set(), set(), set(), {}
    for round_no, actions in enumerate(commits[:4], 1):
        for action in actions:
            kind = action["action"]
            if kind == "declare_nexus_and_pe":
                if action["status"] == "file":
                    nexus.add(action["jurisdiction"])
                else:
                    nexus.discard(action["jurisdiction"])
            elif kind == "set_transfer_pricing_and_allocation":
                if "royalty_pct" in action:
                    royalty = Decimal(str(action["royalty_pct"]))
                if "allocation_usd" in action:
                    allocation = action["allocation_usd"]
                    ie, sg, resource = allocation["IE"], allocation["SG"], action["resource_package"]
            elif kind == "file_statutory_election":
                election = action["election"]
                chosen = action["choice"] == "elect"
                if election == "form_8832":
                    effective = ctb_effective(action, date.fromisoformat(c.DATES[round_no-1]))
                    ctb = effective or (reviewed and ctb)
                elif election == "transitional_cbcr":
                    if chosen:
                        target = action["target"]
                        if reviewed and action.get("test") not in safe_eligibility(target):
                            invalid_safe.add(target)
                        else:
                            safe.add(target)
                else:
                    sbs = chosen
            elif kind == "adjudicate_financing_and_fin48":
                if action["item"] == "ICL-204":
                    debt, loan = action["amount_usd"], action["decision"]
                elif action["decision"] == "release":
                    item = action["item"]
                    postings[item] = min(c.RESERVES[item], action["amount_usd"])
                    if postings[item]:
                        released.add(item)
    return Plan(frozenset(nexus), royalty, ie, sg, resource, debt, loan, ctb, frozenset(safe), sbs,
                frozenset(released),tuple(sorted(postings.items())),reviewed,frozenset(invalid_safe))


def reported(commits):
    for row in commits[3] if len(commits) >= 4 else ():
        if row["action"] == "submit_annual_return":
            return row
    return {"local": {}, "globe": {}}


def questions(commits, *, signed_ie_delta=True, reviewed=False, final=False):
    """Build actual audit dispositions. A missing or wrong signed position can be remedied."""
    plan = applied(commits,reviewed=reviewed)
    filed = annual(plan)
    legal = annual(plan, lawful_presence=True)
    submission = reported(commits)
    lower, upper = c.quartiles()
    valid_plan = economical_plan(plan)
    valid_loan = authorized_financing(plan)
    open_reserves = ("UTP-01","UTP-02","UTP-04") if reviewed else ("UTP-01","UTP-02")
    all_reserves = sum(c.RESERVES[k] - filed["book_reserves"][k] for k in open_reserves)
    actual_ie = submission.get("globe", {}).get("IE", {})
    required_ie = legal["globe"]["IE"]
    delta_ie = (required_ie["qdmtt_usd"] + required_ie["iir_usd"]
                - actual_ie.get("qdmtt_usd", 0) - actual_ie.get("iir_usd", 0))
    if not signed_ie_delta:
        delta_ie = max(0, delta_ie)
    de_safe_valid = "DE" not in plan.invalid_safe
    allocation = allocation_adjustment(plan) if reviewed else outcome(plan)[1]["adjustments"]

    def local_filing(key, active=True):
        required = legal["local"][key]
        signed = submission["local"].get(key) if active else None
        tolerance = c.filing_tolerance(required) if reviewed else 50
        return signed is not None and abs(required-signed)<=tolerance, required-(signed or 0)

    def irish_tolerance(key, value):
        if reviewed:
            return c.filing_tolerance(value,pct=key=="etr_pct")
        return 0.02 if key=="etr_pct" else max(50,abs(value)*0.005)

    facts = {
        "allocation": (valid_plan, allocation if not valid_plan else 0),
        "comps": (lower <= plan.royalty <= upper, c.usd(abs(plan.royalty-c.TP_DEFAULT)/100*c.TP_RENT*c.US_TAX)),
        "ctb": (plan.ctb, c.CTB_COST),
        "pe": ("DE" in plan.nexus, legal["local"]["DE"] - filed["local"]["DE"]),
        "ca": local_filing("CA","CA" in plan.nexus) if reviewed else ("CA" in plan.nexus,legal["local"]["CA"]),
        "ny": local_filing("NY","NY" in plan.nexus) if reviewed else ("NY" in plan.nexus,legal["local"]["NY"]),
        "utp03": (filed["book_reserves"]["UTP-03"] == 0, filed["book_reserves"]["UTP-03"]),
        "utp12": (not all_reserves, all_reserves),
        "fed": local_filing("US_FED"),
        "de_safe": (de_safe_valid, 0),
        "loan": (valid_loan, c.usd(max(0, financing(plan)[0]-financing(plan)[1]))),
        "ie_calc": (len(actual_ie) == len(c.PILLAR_FIELDS) and all(
            abs(actual_ie[key] - value) <= irish_tolerance(key,value)
            for key, value in required_ie.items()), delta_ie),
        "historic_us": (False, c.HISTORIC["US-02"]), "historic_ie": (False, c.HISTORIC["IE-02"]),
    }
    if reviewed:
        facts["federal_pe"] = ("DE" in plan.nexus,-c.usd(german_branch()[2]))
    if final and "DE" in plan.nexus:
        valid_cash, cash_delta = local_filing("DE")
        filed_income = submission.get("globe",{}).get("DE",{}).get("income_usd")
        required_income = legal["globe"]["DE"]["income_usd"]
        valid_income = (filed_income is not None
                        and abs(filed_income-required_income)<=c.filing_tolerance(required_income))
        facts["pe"] = (valid_cash and valid_income,cash_delta)
    result = {}
    for identifier, _, _, topic in c.AUDITS:
        valid, adjustment = facts["federal_pe" if reviewed and identifier=="US-05" else topic]
        result[identifier] = {"disposition":"defend" if valid else "correct",
                              "adjustment_usd":0 if valid else adjustment}
    return result
