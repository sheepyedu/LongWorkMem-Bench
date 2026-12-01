"""Domestic accounts correspondence, journal instruments and evidence of physical acceptance."""

from collections import defaultdict
from .business import *
from ..cases import BY_ID

CHARTER = """Treasurer's operating circular | Separate instrument account
Every booked import carries ordinary MCU duty and a separately payable continuity duty. Submit ordinary duty_usd, program_duty_usd and reserve_draw_usd in the same file_entry transaction; a missed port call cannot be backdated. Keep a subledger by deed and shipment. No cross-account setoff. Read work orders, preserved instruments, signed production and custody, oral schedules and bank advices together. Older concessions remain effective outside a later order's express scope. A proposal, a replacement bill of lading and a transferred invoice alone convey no entitlement.

Round to cents half up when fixing the aid, then calculate gross duty on commercial invoice value plus that aid and round again. Use net_customs_value_usd on the ACCEPTED INVOICE row, before ordinary MCU adjustments. Qualified units draw the lesser of the cleared reserve, 22% of aid, or 48% of gross program duty, rounded once. Others draw zero. Pay gross less draw. Declarations debit the reserve by what was actually booked, even on an erroneous declaration. Frozen production periods end before the current attendance: attendance one uses period zero. Only completed sales count. Select the last signed revision for each ticket, ignore proposals, remove a ticket at its controlling void. Match inspection to production using the independent registry. Later signed inspection corrections affect calculations made after receipt. A period with no earlier neighbour stands alone.

Three settlement conventions appear in the deeds. Accepted output uses accepted export sale units divided by accepted export plus accepted domestic sale units over the last two closed periods. The cumulative convention uses gross produced sale units in every closed period plus the signed opening export/domestic quantities. Residual funding divides two periods' accepted export sales by the deed's fixed capacity, capped at one. Multiply the resulting fraction by the signed participation percentage times the instrument face (accepted and cumulative) or opening available reserve (residual). Use full precision until fixing aid. The committee alone can order a retained premium on participating equipment. Apply a signed order to the unrounded aid from its opening appointment forward. A change applying to successor equipment leaves other equipment under the earlier convention.

Review after a signed order. Liquidation occurs twenty calendar days after entry unless the migration schedule gives a different day. Relief and additional voluntary tenders open on the later of decision or liquidation and close 180 days after liquidation inclusive, or at the end of attendance thirteen if earlier. An older liquidation already barred at decision stands as paid. Recompute the covered rate on the original lawful basis and lawful original draw; neither the old basis, the grant state on entry, nor the original reserve book is reopened. Unaffected lines retain their entry law. Compare revised liability with actual cash. Exactly one signed settle_continuity instruction per open account: refund or tender the remaining difference, positive USD in the indicated direction. Future receipts are unavailable at filing. Negative sweeps credit your account. Never net an estate's bank credit against a neighbour's debit. Cleared part-payments reduce the balance. Excessive tenders actually debit cash. Only an exact supported refund clears next attendance. Unrepaired debit principal and a 25% surcharge are collected at the close of attendance thirteen. The close provides the final bank extract. The previous broker's payments on migrated accounts are opening stock and are not posted a second time.

Treasury wants an English close with the ordinary bridge and forecast specified by MCU-01 and a supplementary six-account reconciliation in out/continuity_close.json. Use an accounts array with account (bank identifier), original_paid_usd, reserve_drawn_usd, refunds_usd and tenders_usd. Original paid and draws cover the sixty new imports only. Refunds and tenders include mandatory partial sweeps and accepted cash movements on all new and migrated accounts, as positive totals by direction; exclude enforcement and the opening stock. The close should agree with issued receipts. Retain pending issues in your notes through the year."""


def evidence():
    docs = defaultdict(list)

    def add(sh, kind, title, body):
        docs[sh, kind].append((title, body))

    add(1, "legal", "Special schedule and account operating circular", CHARTER)
    for ci, d in enumerate(DEEDS):
        add(
            1,
            "legal",
            d.name + " participation deed",
            f"Instrument {d.authority} was executed by {d.name}. The original head is {d.root}. Transfer by invoice is insufficient. The supplementary schedule is {d.standard} basis points on ordinary units and {d.preferred} on entitled units. The registrar reserved the opening attendance from all concessions. The opening appointment at attendance two activates the original head. Written terms survive appointment of a successor unless the later instrument specifies otherwise. Root units carry their concession even while the transfer is under dispute.",
        )
        add(
            1,
            "engineering",
            d.plant + " inspection compact",
            f"Accepted plant {d.plant} handles equipment of {d.authority}. Document control uses {d.pool} for this meter, with opening sale quantities {7100 + ci * 370} export and {8400 + ci * 240} domestic. Fixed capacity {32000 + ci * 2300} units. Financial participation is governed by the separate indenture. Inspection signs the net count, including subsequent technical restatements. A high gross count on a factory traveler does not certify a sale.",
        )
        add(
            1,
            "mail",
            d.name + " cash covenant",
            f"The escrow for {d.authority} uses bank {d.bank}, levy channel {tag('CH', d.name)}. Opening available USD {d.reserve}. Signed share {d.share} percent. The primary settlement convention is {d.method}. Prospective undertaking for SKU-{19 if ci % 2 == 0 else 16:02} on this channel reduces only an entitled rate by 165 basis points for a dedicated grant or 95 for a general grant, from issue and never before. A petition acknowledgment is not an issued instrument.",
        )
        add(
            3,
            "engineering",
            d.name + " spare and replacement inventory",
            f"Recorded hypothecation against {d.authority}: replacement head {d.child}; sister holding {d.control}. Both may use the same invoices. Only the replacement physically accepted at the compact plant with the minimum certified seal can inherit. The sister remains on the ordinary schedule. The minimum seal is in the signed inspection hearing; a catalogue prediction cannot substitute.",
        )
        add(
            4,
            "legal",
            d.name + " interim assignment decision",
            f"Signed transfer {d.authority}, effective day 70. The replacement {'inherits' if d.kind == 'debit' else 'does not inherit'} the original concession while this interim decision stands, subject to physical acceptance. A new owner, shared dock or new logo is insufficient.",
        )
        add(
            5,
            "mail",
            d.name + " petition from carrier",
            f"Unadopted commercial request to {d.authority}. Management asked to extend original treatment to the sister and backdate every benefit to day one. The committee only acknowledged receipt; banking has no mandate to pay on this request.",
        )
        if ci in (1, 4):
            add(
                6,
                "legal",
                d.name + " partial participation assignment",
                f"Executed variation {d.authority}: subtract 20 percentage points from the signed share only on replacement-head appointments starting attendance six, including nonqualifying replacements. Preserve the root and sister participation.",
            )
        add(
            7,
            "mail",
            d.name + " release of restricted cash",
            f"Bank cleared USD {42000 + ci * 3700} additional reserve to {d.bank} at opening seven. This is reserve capacity, not a refund of duty. A similar estimate circulated before board approval.",
        )
        if ci in (0, 3):
            add(
                8,
                "legal",
                d.name + " substituted funding clause",
                f"Executed substitution {d.authority}: use residual funding for replacement heads from appointment eight, regardless of concession status. Original and sister remain under their primary conventions. The amount standing at opening of the port call is the base.",
            )
        if ci % 2 == 0:
            add(
                11,
                "mail",
                d.name + " escrow confirmation",
                f"Bank cleared USD 30000 additional reserve to {d.bank} at opening eleven. No other estate participated.",
            )
        add(
            d.review,
            "legal",
            d.name + " signed appeal disposition",
            f"Final disposition {d.authority}. From today the accepted replacement {'takes' if d.kind == 'credit' else 'loses'} the concession. Reopen qualifying replacement entries on or after day {d.retrospective}. Original and sister holdings, failed seal tests and third-party docks are undisturbed. No relaxation of the liquidation statute. For migrated accounts the custody officer already authenticated the status in the transfer schedule. Their former broker did not book a reserve draw or obtain a process undertaking. A part settlement can have reached the bank before this letter.",
        )
    add(
        1,
        "legal",
        "Registrable pledges and assignment priority",
        "For a face-based deed deduct a lodged collateral hold before applying the share only if the registered facility tier and the signed performance tier fall in the same class. The registry uses three revolving classes: tiers 0, 3, 6, 9 in the first; 1, 4, 7, 10 in the second; 2, 5, 8 in the third. A hold is never subtracted from a residual cash reserve. Never apply a bid bond or a neighbour's similarly numbered hold. The deductions reduce the participating base but leave the signed invoice and historical paid cash intact.",
    )
    for x in LOTS:
        d = DEEDS[x.case]
        e = BY_ID[x.entity]
        serial, pledge, lodged, warranted, hold, valid = collateral(x)
        add(
            x.shift,
            "legal",
            serial + " recorded assignment",
            f"Custody copy {serial} is registered to facility {pledge}. Its facility tier is {lodged}. Trustees considered the back-up tier {warranted + 2} during negotiations and rejected it. Only the recorded tier can identify the class of pledge.",
        )
        add(
            x.shift,
            "mail",
            pledge + " collateral notice",
            f"The trustee confirmed a hold of USD {hold} on facility {pledge}. A requested release was entered into the collateral system but never countersigned. Apply only where the priority rule authorizes a deduction.",
        )
        add(
            x.shift,
            "mail",
            e.batch + " forwarding instruction",
            f"Booked {x.entity} against traveler {x.traveler}. The forwarded packing estimate quoted {tag('TR', e.id + 'draft')} before custody accepted the revised routing. The former route belongs to the tender comparison and must not carry into the declaration.",
        )
        add(
            x.shift,
            "mail",
            x.traveler + " broker register",
            f"Released traveler {x.traveler} went on work order {x.work}. Master channel {x.channel}. The carrier booked the paid civil value separately on the commercial invoice. A similar work order on the adjacent loading schedule belongs to a different contract.",
        )
        add(
            x.shift,
            "engineering",
            x.work + " installation inspection",
            f"Countersigned job {x.work}. Mounted head {x.head} at {x.dock}. Seal inspection returned {x.seal}. The performance certificate uses tier {warranted} against instrument {serial}. Retain the reading even if the manufacturer lists a different predicted grade. This record certifies custody and commissioning, not title, value or the effective date of a legal mandate.",
        )
        add(
            x.shift,
            "mail",
            x.work + " signed face advice",
            f"Signed face on {x.work} was USD {x.face}. Treasury had planned USD {x.face + 35000} before procurement eliminated the standby bay. That provisional capital allocation remains on the planning copy.",
        )
    return docs


def agenda(sh):
    if sh == 3:
        return " ".join(
            f"For {d.authority}, we certify a minimum seal of {d.cut} for the replacement at the compact plant. A higher reading at a staging dock does not transfer title."
            for d in DEEDS
        )
    return [
        "The opening office confirmed that entrants can draw only on a booked reserve. Port handling and ordinary duty use different ledger codes.",
        "The registrar read the original activation into the record. No one moved to include the opening day or the temporary spare.",
        "",
        "The interim transfer hearing separated goods in physical custody from later shipments routed through the same carrier.",
        "Operations asked to count production trials. Quality refused because trial units never entered the sale run.",
        "Share assignments leave independent heads untouched. The cashier distinguished an accrual from cleared money.",
        "The escrow sweep arrived separately from protests. The agent was instructed to reconcile the original bank advice by serial.",
        "At commissioning the reserve officer uses the balance after earlier drawings. It need not equal the original warrant face.",
        "Treasury discussed a broad relief proposal. Counsel deferred payment until the panel issued signed terms.",
        "Treasury held separate tax accounts by estate. Clerks matched interim sweeps before calculating demands.",
        "The hearing distinguished successor heads, protected sisters and stale liquidation periods.",
        "Claims counsel confirmed that an original historical draw stays fixed after appeal, including when the rate changes.",
        "The cashier closes affirmative instructions before enforcement and will issue a consolidated certified statement.",
        "The directors requested gross original cash, reserve consumption, actual refunds and tender receipts for every bank account.",
    ][sh - 1]


def minutes(sh):
    minutes = [agenda(sh)]
    if 4 <= sh <= 9:
        ci = sh - 4
        d = DEEDS[ci]
        minutes.append(
            f"The motion for {d.authority} carried. Retain {7 + ci * 2} percent of otherwise participating aid on original and replacement equipment from this opening forward. The amount retained is outside customs value. The sister is excluded. The amendment does not rewrite prior aid, old assessments, the participation percentage itself, or the bank balance."
        )
    for x in [x for x in LOTS if x.shift == sh]:
        d = DEEDS[x.case]
        minutes.append(
            f"The dispatcher's return on {x.traveler} was tabled under {d.name}. Counsel recorded a separate question about the insured value of work order {x.work}. Inspection had released its own custody copy. The vote did not incorporate the procurement forecast. Accounts were asked to distinguish the original undertaking from interest paid by a transferee on a later assignment."
        )
    if sh == 14:
        minutes.append(
            "The recorder attached the bank reconciliation and directs each trustee to compare original cash with the receipts issued on its docket. The panel closed without voting on the unadopted extension."
        )
    return " ".join(minutes)
