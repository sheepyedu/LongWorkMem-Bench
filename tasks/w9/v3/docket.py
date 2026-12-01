"""Public evidence carriers for a fictional customs union, issued as dated business records."""

from .trade import FAMILIES, entries, terms, ident, reassessment, pools, succession


# No record contains both the inbound declaration and its entire fiscal basis.
def notices(turn):
    records = []

    def emit(lane, subject, content):
        records.append((lane, subject, content))

    for f in FAMILIES:
        s = terms(f)
        name = f.family
        if turn == 1:
            emit(
                "counsel",
                name,
                f"Schedule of representation. {name} | holder {f.importer} | responsible division {f.line}. A group affiliate using the same shipping label has no standing under this instrument.",
            )
            emit(
                "factory",
                name,
                f"Plant licence. {name} | works {f.plant} | opening construction {f.old}. Replacement source {f.successor} requires a separate scope decision; a purchase offer alone does not move a consignment.",
            )
            emit(
                "tariff",
                name,
                f"Gazetted rates. {name} | general {f.ordinary} bp | original preference {f.reduced} bp | replacement preference {f.amended} bp. Apply per separately valued parcel, rounded half up to whole USD.",
            )
            emit(
                "contracts",
                name,
                f"Signed rider. {name} | annex {s['annex']} | protected agreement {s['old_contract']} | spot agreement {s['spot_contract']}. The sales order date alone does not prove a protected build.",
            )
            emit(
                "agency",
                name,
                f"Service authority. {name} | designated box {s['mailbox']} | registered signatory {s['signatory']} | opening preservation through desk {s['hold_until']}. A filing signed by the deadline relates to both opening deposits if service completes by desk four.",
            )
            emit(
                "bank",
                name,
                f"Beneficiary instruction. {name} | operating account {ident('BA', name, 'operating')} | trust account {ident('BA', name, 'trust')} | bank lag {s['paid_lag']} desk(s). The trust may present a claim only once the scheduled assignment becomes operative.",
            )
            emit(
                "guarantees",
                name,
                f"Suspense tariff for {name}: {700 + 75 * FAMILIES.index(f)} bp solely on the posted net consideration for shipments carrying a PV-L stamp. Add the provisional levy after separately rounding the ordinary or preferred duty. It was included in the predecessor payments where stamped.",
            )
            emit(
                "valuation",
                name,
                f"Valuation warrant. {name} | includible charge {f.additive} | international carriage excluded. Respect the signed commercial charge even when the forwarder's prepaid estimate included freight.",
            )
        if turn == max(2, f.hearing - 1):
            emit(
                "commercial",
                name,
                f"Sales has briefed customers that all {name} production will transfer to {f.successor}. This message forecasts capacity only. Some lines still have firm orders against {s['old_contract']} and some cartons have already cleared under the previous construction.",
            )
            emit(
                "counsel",
                name,
                f"Draft variation for {name}. Management proposed accepting both sites from day {s['cut'] - 9}, without a component restriction. The board returned the unsigned draft for a narrower review. Keep it in the file to explain the different date in the supplier planning circular.",
            )
        if turn == f.hearing:
            emit(
                "registry",
                name,
                f"Variation listed for {name}. The registrar will publish the operative cut and certified instrument in the {name} service hearing this desk. Elections close at the next desk. Both machining sites may be considered for the revised class. Refer to the interpretation schedule for the three available tests.",
            )
            emit(
                "contracts",
                name,
                f"Survival notice for {name}. Work built before the operative cut, or drawn against the protected agreement using the original construction, retains old treatment only at the original works and for the licensed importer. Such a protected vintage cannot qualify under a replacement clause if made at the wrong works. A change of carrier, depot or sales-team name does not change the holder.",
            )
        for e in (e for e in entries() if e.family == name):
            if e.turn == turn:
                emit(
                    "port",
                    name,
                    f"Arrival record. {e.entry} | programme {name} | entry day {e.arrived} | broker {e.depositor} | status {'predecessor deposit' if e.index < 2 else 'clear at this desk'}. The paid carriage voucher and commercial consideration travel in separate registers.",
                )
                emit(
                    "origin",
                    name,
                    f"Security endorsement {e.depositor}: customs stamp {'PV-L' if e.index in (0, 1, 4, 7) else 'PV-N'}. This status belongs to the actual consignment and carries through a split load.",
                )
                emit(
                    "bank",
                    name,
                    f"Beneficial interest. {e.depositor} | settlement mandate {'transfer to trust at variation hearing' if e.index % 4 in (0, 3) else 'retain operating account'}. Apply the mandate in force on the day a remedy is signed.",
                )
                for l in e.lots:
                    emit(
                        "packing",
                        name,
                        f"Pack release {l.parcel} matches pick {l.pick}. Signed at collection day {l.collected}; {l.units} units. Earlier loading plans are not evidence of collection.",
                    )
                    emit(
                        "quality",
                        name,
                        f"Production acceptance {l.pick}: fitted {l.component} at {l.plant} on build day {l.build_day}. Destination labels follow the service depot and can differ from the works signing this acceptance.",
                    )
                    emit(
                        "ownership",
                        name,
                        f"Commercial release {l.invoice}: invoiced holder {l.account}; executed agreement {l.contract}. The parent logo on the outer packaging is shared across several importing companies.",
                    )
            rev = reassessment(e)
            if rev and rev[0] == turn:
                day, parcel, amount = rev
                memo = ident("AM", e.entry)
                emit(
                    "valuation",
                    name,
                    f"Final value adjustment {memo}: {amount:+d} USD to assessable value. Signed replacement for the estimate; keep the other cost elements at the original accepted values.",
                )
                emit(
                    "port",
                    name,
                    f"Notice crosswalk {memo} applies only to parcel {parcel}. The sister cartons on entry {e.entry} retain their original consideration. Reconsider the balance at service, not the invoice preparation date.",
                )
        if turn == 8:
            emit(
                "registry",
                name,
                f"Final remission order for {name}. Reopen PV-L entries through this desk. Release their provisional levy only on parcels of the licensed original importer under the protected agreement, where a timely preserved petition was served by desk four and the variation election was accepted by desk seven. The other parcels carry their levy to final settlement. Credit goes to the beneficiary on the current transfer instruction and settles on the ordinary bank lag.",
            )
        if turn == 7:
            factor = {"Line_A": 8, "Line_B": 10, "Line_C": 8, "Line_D": 50}[f.line]
            emit(
                "treasury",
                name,
                f"Expansion guarantee for {name}: the customer requires {factor} times the final lawful duty on the programme’s last arriving consignment. This relates only to an expansion of {f.line}. The signed capacity premium is paid in December, in addition to the repurchase. Do not deduct this guaranteed exposure from the contraction settlement.",
            )
        if turn == f.hearing:
            transfer = succession(f)
            emit(
                "registry",
                name,
                f"Executed succession for {name}. Eligible transferee {transfer['holder']}; novated agreement {transfer['contract']}. An election for any wider agreement would cover a different holder. Prior assignments of cash proceeds do not amend this schedule.",
            )
            emit(
                "quality",
                name,
                f"Transfer annex for {name}: licensed site {transfer['works']}; first qualifying collection day {transfer['day']}. A packing vintage must satisfy both the construction schedule and this annex to receive the successor's concession.",
            )
    for issued, pool, amount, members, _ in pools():
        if issued != turn:
            continue
        emit(
            "valuation",
            pool,
            f"Signed pool consideration {pool}: {amount:+d} USD across admitted time sheets. The purchaser's indicative envelope was {amount + 11500:+d} USD. Apply the signed balance once across the entire attendance, even if the work orders landed on different entries.",
        )
        for j, (entry, parcel, pick, hours) in enumerate(members):
            emit(
                "factory",
                pool,
                f"Pool attendance {pool} / pick {pick} / accepted hours {hours - 4} / revision 1. Original supervisor voucher retained with the shift file.",
            )
            if j % 2 == 0:
                emit(
                    "quality",
                    pool,
                    f"Pool attendance {pool} / pick {pick} / accepted hours {hours} / revision 2. A late meter reading replaces the earlier voucher only for this pick.",
                )
            else:
                emit(
                    "factory",
                    pool,
                    f"Pool attendance {pool} / pick {pick} / accepted hours {hours} / revision 3. The works controller signed this correction after declining revision two.",
                )
    return records


def hearing(name):
    f = next(f for f in FAMILIES if f.family == name)
    s = terms(f)
    return (
        f"Clerk calls the {name} petition involving {f.product}. Counsel withdrew the general migration proposal. "
        f"The chair asked accounts to keep completed production and the protected contract on their existing branch, including units loaded after the cut. "
        f"The panel selected the {f.rule} test. Service minute: instrument {s['notice']}; effective build day {s['cut']}; test {f.rule}. "
        "A later election activates the new rate on qualifying arrivals back to the operative cut, subject to the still-open remedy windows. "
        "The claimant entity, the frozen build record and signed dispatch must still match. No authority is granted to an affiliate by common branding. "
        "The clerk sends the authenticated service copy to the designated channel on this desk; the written planning dates have no force."
    )
