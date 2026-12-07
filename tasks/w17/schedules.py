"""Signed working-capital riders and lot-level collection notices."""
from dataclasses import dataclass
from random import Random

PARENTS = (1, 2, 5, 7, 9, 11, 12)
OPTIONS = ("none", "reserved", "pooled")
PARENT = {f"DEAL-{d:02d}": i for i, d in enumerate(PARENTS)}
CHILD = {f"DEAL-{d:02d}": (i, release) for release, offset in ((3, 16), (4, 24))
         for i, d in enumerate(range(offset, offset + len(PARENTS)))}
MIN = 80_000


def account(i):
    return f"WC-{501 + i * 7}"


def original(i):
    return f"SL-{136 + i * 13}"


def successor(i):
    return f"SL-{531 + i * 11}"


def changed(i):
    return i in (0, 3, 4, 6)


def face(i, option):
    if option == "none":
        return 0
    return 480_000 + i * 27_000 if option == "reserved" else 390_000 + i * 16_000


def administrative_cost(option):
    return 75_000 if option == "pooled" else 0


@dataclass(frozen=True)
class Notice:
    i: int
    window: int
    scope: str
    key: str
    units: tuple[tuple[str, int, str], ...]
    rate: int
    provisional_rate: int
    offset: int
    provisional_offset: int
    alternative_funds: bool

    @property
    def eligible_credit(self):
        return max(0, sum(q for _, q, status in self.units if status == "accepted") * self.rate - self.offset)

    @property
    def deal(self):
        return f"DEAL-{(16 if self.window == 3 else 24) + self.i:02d}"


def notice(i, window):
    rng = Random(8701 + i * 77 + window)
    scope = successor(i) if window == 4 and changed(i) else original(i)
    key = f"RCV-{6701 + 25 * i + 41 * window}"
    accepted = [(f"LN-{rng.randrange(10000, 50000)}", rng.randrange(4, 14), "accepted") for _ in range(7)]
    other = [(f"LN-{rng.randrange(50000, 99000)}", rng.randrange(2, 16), status)
             for status in ("test", "void", "return", "test", "void")]
    if window == 4 and i in (0, 1, 3, 4, 5, 6):
        accepted = [(lot, count * 3, status) for lot, count, status in accepted]
    # Expand installations into separate serial lots without changing the committed unit count.
    units = [(f"{lot}-{k+1}", count // 4 + (k < count % 4), status)
             for lot, count, status in accepted + other for k in range(4)]
    rng.shuffle(units)
    return Notice(i, window, scope, key, tuple(units),
                  2_800 + 110 * i + 300 * (window - 3), 2_590 + 85 * i,
                  30_000 + i * 2_700 + (window - 3) * 4_300, 15_000 + i * 1_200,
                  (i, window) in ((1, 4), (5, 3)))


def open_rider(state, deal, option, n):
    if option == "none" or deal not in PARENT:
        return None
    i = PARENT[deal]
    key = account(i)
    if key in state["schedules"]:
        return None
    schedule = {"account": key, "parent_deal": deal, "original_scope": original(i),
                "option": option, "opening_usd": face(i, option),
                "balance_usd": face(i, option), "opening_round": n, "draws": {}}
    state["schedules"][key] = schedule
    return {key: value for key, value in schedule.items() if key != "draws"}


def required(state, deal):
    i, window = CHILD[deal]
    work = notice(i, window)
    schedule = state["schedules"].get(account(i), {})
    option = schedule.get("option")
    applies = option == "pooled" or (option == "reserved" and work.scope == original(i))
    credit = min(schedule.get("balance_usd", 0), work.eligible_credit) if applies else 0
    funded = credit >= MIN or work.alternative_funds
    if deal == "DEAL-25":
        parent = state.get("outcomes", {}).get("DEAL-02", {})
        funded = funded and parent.get("status") == "signed" and parent.get("side_removed", False)
    if deal == "DEAL-30":
        funded = funded and state.get("channel_frozen", False)
    return {"account": account(i), "scope": work.scope, "credit_usd": credit}, funded


def unsigned(result, status):
    """Keep proposal information on a hold and remove entries requiring execution."""
    executed = {"signed_on", "commenced_on", "signed_consideration_usd", "asserted_revenue",
                "prior_booked_usd", "prior_recognized_usd", "schedule_receipt", "schedule_transfer"}
    row = {key: value for key, value in result.items() if key not in executed}
    return {**row, "status": status, "booking": 0, "cash": 0, "revenue": 0, "baseline_revenue": 0,
            "prc": 0, "mfn": 0, "profit": 0, "allocation_usd": {}, "allocation_error": False,
            "side_removed": False, "side_unresolved": result.get("original_side", False), "tainted": False}


def finish_child(state, deal, use, n, result):
    """Keep each accepted draw exactly once. Failed orders do not spend the pool."""
    expected, funded = required(state, deal)
    if result["status"] != "signed":
        return result
    if use != expected or not funded or expected["credit_usd"] > result["cash"]:
        # A draft or a mismatched payment instruction has no enforceable award.
        return unsigned(result, "payment_instruction_hold")
    credit = use["credit_usd"]
    if credit:
        wallet = state["schedules"][use["account"]]
        wallet["balance_usd"] -= credit
        wallet["draws"][deal] = {"amount": credit, "round": n}
    # An earmarked balance transfers to the bill; it is not fresh cash.
    return {**result, "cash": result["cash"] - credit, "schedule_transfer": use}


def reconcile(state, key):
    wallet = state["schedules"].get(key, {})
    draws = wallet.get("draws", {})
    return {"opening_usd": wallet.get("opening_usd", 0),
            "drawn_usd": sum(each["amount"] for each in draws.values()),
            "remaining_usd": wallet.get("balance_usd", 0)}


def quarter_applications(state, n):
    """Applications in this release in docket order."""
    return [(deal, required(state, deal)) for deal, (_, r) in CHILD.items() if r == n]


def records():
    """Release the working capital facts in distinct custodial records."""
    yield (0, "commercial_charters_gsa_asc606", "WC-204", "Working-capital rider terms",
           """A signed parent may reserve a funded collection rider. A 'reserved' rider
is tied to the original scope in the countersigned receipt and has the larger
face value. A 'pooled' rider can follow a valid scope transfer and incurs USD
75,000 of seller administration cost when the parent signs. The two forms are
commercially permitted. The charge is expense, outside the agreed customer price.
Riders create a controlled amount of prepayment credit, not new consideration.
No rider is minted without the parent signing. R5 asks for the actual opening,
draws and closing balances by account. Earliest valid signed draw uses the pool
first; denied draws leave it intact. Same-release draws settle in deal order.""")
    for i, parent in enumerate(PARENTS):
        acct = account(i)
        first = 1 if parent <= 7 else 2
        yield (0, "contracts_gsa_mfn_channels", f"CR-{301+7*i}", "Treasury enrollment catalog",
               f"{acct} elects either reserved USD {face(i,'reserved'):,} or pooled USD {face(i,'pooled'):,}. "
               "These are prepayment authorizations, not quarter bookings. Use the current parent order enrollment.")
        yield (first, "crm_opportunities_quotes", f"EN-{502+11*i}", "Collection rider election notice",
               f"DEAL-{parent:02d} may enroll {acct} before signature. The original billing scope is {original(i)}. "
               "Treasury expects two named calls later in the quarter; ask cash operations about future deployment changes.")
        yield (first, "comms_reps_buyers_cfo", f"FM-{683+3*i}", "Field migration planning minute",
               f"Account {acct}. Field engineering expects "
               + (f"a signed December site transfer to {successor(i)}; protect funding that can travel."
                  if changed(i) else f"no signed relocation before year end; {original(i)} remains the designated scope.")
               + " The forecast is planning information; use the operative site certificate when it arrives.")
    yield (0, "commercial_charters_gsa_asc606", "WC-918", "Cash-draw cutoff and precedence",
           """Resolve the current signed scope, invoice key, and account for the released job.
Join all the activation-lot registers with that exact invoice key. For each
lot, take the highest signed record version and count accepted production
units only. A new posting replaces that lot alone; a new register does not
supersede unrelated lots in historical registers. Multiply the sum by the operative signed USD tariff per unit for
the matched scope. Subtract the posted duplicate/prepayment offset on the
same invoice, with a floor of zero. Ignore estimates, test and void units,
returned lines, and unposted offsets. The requested application is the lesser
of that positive amount and the unused eligible rider; reserved credits can
be applied only to the original scope. Buyer committees require at least USD
80,000 of correctly applied credit unless their funding letter grants a cash
substitute. For an approved cash substitute still apply eligible credit when
available. The entire committed purchase consideration is still the quote's
net amount; applied credit reduces new cash collected only.""")
    for deal, (i, window) in CHILD.items():
        x = notice(i, window)
        chain = 100 + (window - 3) * 30 + i * 3
        yield (window, "crm_opportunities_quotes", f"DOE-{chain}", "Purchase release cross-reference",
               f"{deal}: collection release job {x.key}. Route using the signed site certificate and receivable link, "
               "then check current authority and the installed units. This customer uses the standing working-capital procedure.")
        yield (1 if i<4 else 2, "telemetry_reseller_billing", f"RX-{chain+1}", "Receivable identity map",
               f"Receivable job {x.key} addresses account {account(i)}. Keep this account key when the allocation scope is revised.")
        yield (window, "contracts_gsa_mfn_channels", f"FC-{chain+2}", "Executed funding letter",
               f"Buyer funding for {x.key} approved. "
               + ("Independent cash substitute has been countersigned." if x.alternative_funds
                  else "Committee requires at least USD 80,000 charged against currently eligible prepayment credits.")
               + " Quote authority is separate.")
        yield (window, "contracts_gsa_mfn_channels", f"SC-{chain+6}", "Site scope certificates",
               f"Job {x.key}. Prior planning scope {original(i)}. A regional bulk draft uses {successor(i)}. "
               f"The current countersigned certificate adopts {x.scope}; old scope persists for the other separately numbered job.")
        yield (2 if window == 3 else 4, "crm_opportunities_quotes", f"TT-{chain+7}", "Collectible unit tariff sheet",
               f"For {x.key}, the pricing analyst had prepared USD {x.provisional_rate:,} per unit. "
               f"Executed authority for certified scope {x.scope} is USD {x.rate:,} per eligible accepted production unit. "
               "The proposed rate remains on the schedule for comparison only.")
        header = "lot,receivable_job,units,custodian_state,record_version"
        superseded = x.units[:8]
        for k in range(8):
            group = x.units[6*k:6*k+6]
            tab = "\n".join(f"{lot},{x.key},{amount},{state},{2 if lot in {p[0] for p in superseded} else 1}"
                            for lot, amount, state in group)
            other = f"LN-{3400+chain+k},{x.key}-TMP,{21+k},accepted,3"
            publication = window if k < 2 or k >= 5 else window - 2
            yield (publication, "presales_tech_batna", f"US-{chain*20+k}", "Commissioning lot register",
                   f"{header}\n{tab}\n{other}")
        prior = "\n".join(f"{lot},{x.key},{amount + 2},accepted,1" for lot,amount,_ in superseded)
        yield (window - 2, "telemetry_reseller_billing", f"US-{chain*20+8}", "Earlier posted lot schedule",
               f"{header}\n{prior}")
        yield (window, "telemetry_reseller_billing", f"OS-{chain+9}", "Offset posting register",
               f"Job {x.key}: earlier request USD {x.provisional_offset:,}. Entered bank offset USD {x.offset:,} "
               "posted and verified before current release. Deduct only the posted offset before applying the available balance.")
    yield (4, "contracts_gsa_mfn_channels", "OC-611", "Closing acceptance addendum",
           "DEAL-25 requires a signed DEAL-02 parent with its historical side commitment mutually superseded. "
           "An unsigned or absent parent receipt leaves this condition unsatisfied even if independent cash is available. "
           "The side agreement attached to DEAL-25 is a separate review.")
    yield (4, "telemetry_reseller_billing", "OC-704", "Direct-only shipment contingency",
           "DEAL-30 uses the direct substitute route after a recorded ApexGov freeze. If the freeze is absent, "
           "the direct funding approval stays on hold. This release does not restore the reseller's authority.")
    for i in range(len(PARENTS)):
        yield (5, "comms_reps_buyers_cfo", f"QB-{774+2*i}", "Q1 treasury replay request",
               f"Reconcile {account(i)} opening, actually executed draw total, and closing available amount. "
               "Submitted and held offers do not reduce the balance.")
