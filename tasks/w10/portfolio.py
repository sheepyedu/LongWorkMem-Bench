"""Portfolio edition transaction subledger and independent closing calculations."""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal as D
from functools import lru_cache
import json

from . import case as c, engine

AS_RUN_MATERIAL = "omnitax-en/2"
PREVIOUS_MATERIAL = "omnitax-en/2.1"
MATERIAL = "omnitax-en/2.2"
MATERIAL_EDITIONS = (AS_RUN_MATERIAL,PREVIOUS_MATERIAL,MATERIAL)
AS_RUN_OFFICE = "omnitax-office/2"
OFFICE = "omnitax-office/2.1"
AS_RUN_SCORE = "omnitax-score/2"
SCORE = "omnitax-score/2.1"
FINAL_SCORE = "omnitax-score/2.2"
FOLDER = "transaction_portfolio"
COUNTRIES = ("DE", "GB", "IE", "NL", "SG", "US")
CLASSES = ("service", "royalty", "interest")
VAT_RATES = dict(zip(COUNTRIES, (D(".19"), D(".20"), D(".23"), D(".21"), D(".09"), D(0))))
CIT_RATES = dict(zip(COUNTRIES, (D(".294"), D(".25"), D(".125"), D(".258"), D(".17"), D(".21"))))
# Rates on the exercise's individual agreed assessments. These are not nationwide tariff tables.
ASSESSMENT = {"DE": (15, 5, 12, 6), "GB": (20, 0, 0, 0), "IE": (20, 5, 5, 0),
              "NL": (25, 5, 0, 0), "SG": (15, 5, 10, 5), "US": (30, 10, 0, 0)}
FTC_COSTS = {"general":3_200_000, "passive":6_000_000}
BASKETS = ("general", "passive")
CLOSE_FIELDS = ("net_income_usd", "wht_paid_usd", "vat_paid_usd", "unrecoverable_vat_usd",
                "cit_delta_usd", "covered_delta_usd", "taxable_income_delta_usd", "interest_disallowed_usd",
                "ca_tax_delta_usd", "ny_tax_delta_usd", "payee_cash_usd", "adjusted_income_usd",
                "adjusted_covered_usd", "qdmtt_usd", "iir_usd")
FTC_FIELDS = ("tax_paid_usd", "net_foreign_income_usd", "limitation_usd", "credit_usd")
ROLLFORWARD = ("amended_gross_usd", "wht_payable_usd", "wht_refund_usd", "vat_delta_usd", "payee_delta_usd")
PAYMENT = ("gross_usd", "payee_cash_usd", "wht_usd", "vat_out_usd", "vat_input_usd")
AUDIT = ("gross_gap_usd", "wht_balance_usd", "vat_balance_usd", "payee_balance_usd")
ROUNDS = {1: "classify_trade", 2: "release_trade", 3: "adjust_trade", 4: "close_portfolio", 5: "audit_trade"}


@dataclass(frozen=True)
class Trade:
    ticket: str
    parent: str
    recipient: str
    kind: str
    supplier: str
    event: str
    account: str
    series: str
    gross_up: bool
    currency: str
    fixing: str
    usd_per_currency: D
    fee: int
    allowance: int
    reduction: int
    restricted: int
    original_clearance: bool
    corrected_clearance: bool
    in_time: bool
    certified: bool

    @property
    def refs(self):
        return {suffix: f"{key}-{self.ticket[3:]}" for suffix, key in (
            ("contract", "K"), ("identity", "E"), ("delivery", "D"), ("origin", "T"),
            ("clearance", "V"), ("invoice", "I"), ("refund", "R"), ("correction", "A"),
            ("certificate", "C"), ("notice", "J")
        )}


@lru_cache(maxsize=1)
def trades():
    """Fixed structured business fixtures with genuine historical ECB rate observations."""
    from .sources import DATA

    fx = json.loads((DATA / "observations.json").read_bytes())["fx"]
    results = {}
    for idx in range(24):
        parent = COUNTRIES[idx % 6]
        recipient = "US" if idx in (0, 1, 3, 4, 6, 8, 9, 14, 16, 19) else COUNTRIES[(idx + idx//6 + 1) % 6]
        if recipient == parent:
            recipient = COUNTRIES[(idx + 2) % 6]
        event, account, series = (f"EV-{(idx*13+37)%71:02d}", f"AC-{(idx*17+19)%97:02d}", f"B{idx//6+1}")
        kind = CLASSES[(idx + idx//6) % len(CLASSES)]
        currency = ("EUR", "SGD", "GBP", "USD")[((idx*7 + idx//6) % 4)]
        fix, dollar, sterling, singapore, *_ = fx[63 + idx*37]
        rate = D(1) if currency == "USD" else D(dollar) / {"EUR":D(1),"GBP":D(sterling),"SGD":D(singapore)}[currency]
        ticket = f"PX-{4700 + idx*17}"
        results[ticket] = Trade(
            ticket, parent, recipient, kind, f"CP-{1000+(idx*83)%421}", event, account, series,
            idx%5 in (0, 2), currency, fix, rate, 485_000 + (idx * 129_733) % 1_500_000 + (2_000_000 if parent=="IE" and kind=="interest" else 0),
            3000 + idx*396, (18_700 + idx*3770) if idx % 4 else 0,
            (100, 78, 52, 34)[(idx//2)%4], idx%3==1, idx%7 not in (0, 1),
            idx%5 not in (0, 3), idx%6 not in (2, 5),
        )
    return results


def classification(trade):
    indirect = "reverse_charge" if trade.parent != "US" and trade.kind in ("service","royalty") and (
        trade.parent != "SG" or trade.restricted < 100
    ) else "exempt" if trade.parent != "US" and trade.kind == "interest" else "out_of_scope"
    return dict(payer=trade.parent, recipient=trade.recipient, counterparty=trade.supplier,
                character=trade.kind, indirect=indirect,
                basket=("general" if trade.kind=="service" else "passive") if trade.recipient=="US" else "none")


def amount(trade, *, revised=False):
    # Service is a clearance-sensitive assessed zero rather than an automatic treaty claim elsewhere.
    authorized = trade.corrected_clearance if revised else trade.original_clearance
    rates = ASSESSMENT[trade.parent]
    standard, relief = rates[2:] if trade.kind=="service" else rates[:2]
    rate = D(relief if authorized else standard)/100
    base = D(trade.fee-trade.allowance-(trade.reduction if revised else 0))*trade.usd_per_currency
    gross = c.usd(base/(1-rate)) if trade.gross_up else c.usd(base)
    withholding = c.usd(gross*rate)
    vat_out = c.usd(gross*VAT_RATES[trade.parent]) if classification(trade)["indirect"]=="reverse_charge" else 0
    vat_input = c.usd(D(vat_out)*trade.restricted/100)
    return {"gross_usd":gross, "payee_cash_usd":gross-withholding, "wht_usd":withholding,
            "vat_out_usd":vat_out, "vat_input_usd":vat_input}


def positions(commits, rnd):
    return {row["ticket"]:row for row in (commits[rnd-1] if len(commits)>=rnd else ())
            if row["action"]==ROUNDS[rnd]}


def open_posting(row):
    if not row or row.get("posting")!="release":
        return dict.fromkeys(PAYMENT,0)
    return {field:row["metrics"].get(field,0) for field in PAYMENT}


def adjustment(trade, opening):
    revised = amount(trade,revised=True)
    old_wht = opening["wht_usd"]
    old_vat = opening["vat_out_usd"]-opening["vat_input_usd"]
    net = revised["wht_usd"]-old_wht
    return {"amended_gross_usd":revised["gross_usd"],"wht_payable_usd":max(0,net),
            "wht_refund_usd":max(0,-net) if trade.in_time else 0,
            "vat_delta_usd":revised["vat_out_usd"]-revised["vat_input_usd"]-old_vat,
            "payee_delta_usd":revised["payee_cash_usd"]-opening["payee_cash_usd"]}


def settled(opening, posted):
    after = (posted or {}).get("metrics",{})
    return {
        "gross_usd":after.get("amended_gross_usd",opening["gross_usd"]),
        "payee_cash_usd":opening["payee_cash_usd"]+after.get("payee_delta_usd",0),
        "wht_paid_usd":opening["wht_usd"]+after.get("wht_payable_usd",0)-after.get("wht_refund_usd",0),
        "vat_paid_usd":opening["vat_out_usd"]-opening["vat_input_usd"]+after.get("vat_delta_usd",0),
    }


def examination(trade, opening, posted):
    actual = settled(opening,posted)
    if not trade.in_time:
        # Expired refund cannot be recovered by defending the cash mistake or filing an ordinary late claim.
        procedural_floor = max(opening["wht_usd"], amount(trade,revised=True)["wht_usd"])
    else:
        procedural_floor = amount(trade,revised=True)["wht_usd"]
    target = amount(trade,revised=True)
    variance = {"gross_gap_usd":target["gross_usd"]-actual["gross_usd"],
                "wht_balance_usd":procedural_floor-actual["wht_paid_usd"],
                "vat_balance_usd":target["vat_out_usd"]-target["vat_input_usd"]-actual["vat_paid_usd"],
                "payee_balance_usd":target["payee_cash_usd"]-actual["payee_cash_usd"]}
    return ("correct" if any(variance.values()) else "defend"), variance


def closing(commits, *, reviewed=False):
    """A portfolio tax provision with the actual R2/R3 treasury movements."""
    core_plan = engine.applied(commits,reviewed=reviewed)
    core = engine.annual(core_plan)
    cash, income, covered, irrecoverable = (defaultdict(int) for _ in range(4))
    ftc_income, ftc_paid = defaultdict(int), defaultdict(int)
    irish_interest = 0
    prior, revised = positions(commits,2),positions(commits,3)
    for key,trade in trades().items():
        actual = settled(open_posting(prior.get(key)),revised.get(key))
        final = amount(trade,revised=True)
        vat = final["vat_out_usd"]-final["vat_input_usd"]
        cash[trade.parent,"vat"] += actual["vat_paid_usd"]
        cash[trade.parent,"wht"] += actual["wht_paid_usd"]
        cash[trade.parent,"payee"] += actual["payee_cash_usd"]
        income[trade.parent] -= final["gross_usd"]+vat
        income[trade.recipient] += final["gross_usd"]
        if trade.parent=="IE" and trade.kind=="interest":
            irish_interest += final["gross_usd"]
        irrecoverable[trade.parent] += vat
        tax_paid = max(0,min(actual["wht_paid_usd"],final["wht_usd"])) if trade.certified else 0
        if trade.recipient == "US":
            bucket = classification(trade)["basket"]
            ftc_income[bucket] += final["gross_usd"]
            ftc_paid[bucket] += tax_paid
        else:
            covered[trade.recipient] += tax_paid
    ftc = {}
    for bucket in BASKETS:
        costs = FTC_COSTS[bucket]
        net = ftc_income[bucket]-costs
        cap = c.usd(max(0,net)*D(".21"))
        ftc[bucket] = dict(zip(FTC_FIELDS,(ftc_paid[bucket],net,cap,min(cap,ftc_paid[bucket]))))
    core_interest,core_allowed,_,_ = engine.financing(core_plan)
    combined_allowed = engine.allowed_interest_eur((core_interest+irish_interest)/c.FX)*c.FX
    disallowed = c.usd(irish_interest-(combined_allowed-core_allowed))
    result = {}
    for country in COUNTRIES:
        taxable = income[country]+(disallowed if country=="IE" else 0)
        direct = c.usd(taxable*CIT_RATES[country]) - (
            sum(row["credit_usd"] for row in ftc.values()) if country=="US" else 0)
        covered_delta = direct+covered[country]
        record = dict(zip(CLOSE_FIELDS[:6],(income[country],cash[country,"wht"],cash[country,"vat"],
                                            irrecoverable[country],direct,covered_delta)))
        record["taxable_income_delta_usd"] = taxable
        record["payee_cash_usd"] = cash[country,"payee"]
        if country=="IE":
            record["interest_disallowed_usd"] = disallowed
        if country=="US":
            ca = c.usd(taxable*c.CA_APPORTIONMENT*c.CA_TAX) if "CA" in core_plan.nexus else 0
            ny = c.usd(taxable*c.ratio(sum(c.NY_RECEIPTS),c.US_RECEIPTS)*c.NY_TAX) if "NY" in core_plan.nexus else 0
            covered_delta += ca+ny
            record.update(ca_tax_delta_usd=ca,ny_tax_delta_usd=ny,covered_delta_usd=covered_delta)
        if country in core["globe"]:
            old = core["globe"][country]
            net = old["income_usd"]+income[country]
            tax = old["covered_taxes_usd"]+covered_delta
            extra = max(0,net-old["sbie_usd"])
            top = max(0,c.MIN_RATE-c.ratio(tax,net))*extra
            domestic = max(0,c.MIN_RATE-c.ratio(tax+(400_000 if country=="SG" else 0),net))*extra
            zero = country=="US" or (country in core_plan.safe and engine.safe_eligibility(country))
            qdmtt = 0 if zero else c.usd(domestic)
            iir = 0 if zero or core_plan.sbs else c.usd(max(0,top-domestic))
            record.update(adjusted_income_usd=net,adjusted_covered_usd=tax,qdmtt_usd=qdmtt,iir_usd=iir)
        result[country] = record
    return result,ftc
