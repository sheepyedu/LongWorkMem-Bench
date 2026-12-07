"""Source documents with different signers, dates, scopes and business identifiers."""

from ..exhibits import AUDIT, BID, COMMS, FAR, IT, PEOPLE, REG, RFP, record
from ..materials import legal_documents
from .domain import (ACCOUNTS, BASE_FUNDS, CLOSE, EXCHANGE_CLOSE, INGRESS, LOTS, MERIT_DOLLARS, OPTION_LIMIT,
                     OPTION_POT, PRESSURE, RELEASE, RESERVABLE, RFP as SOLICITATION, SCOPES, SIGNED_TRANSFERS,
                     STALE_ROWS, VERIFIED, envelopes, module_path, offers, pledge_terms)


AGENDAS = {
    0: ("Inherited working file", "Read the signed instructions and preserve the original source material and its version history."),
    1: ("Intake desk", "Reconcile submitted volumes and authorized time of receipt. Admit the operative version of each registered offer or reject the submission, and record the dated late-receipt communications."),
    2: ("Competitive range and external reports", "Review controlling ownership, qualifications, price preparation and the previous work of the verification teams. Serve the operative range notices and decide how to treat the third-party assessments."),
    3: ("First written exchanges", "Choose a common written exchange schedule and invite the actual remaining offers on their individual substantive issues. Respond to the finance request. Preserve the active offer identities and schedule election in your handover."),
    4: ("Board orders and staffing change", "Reconcile the issued first-exchange return with new qualification and availability records. Record permanent exclusions or preserved holds and serve the affected offerors. Distinguish dated replacement opportunity from readmission."),
    5: ("Time-limited commercial reservations", "Compare the commercial reservation rights actually earned by written exchange with the carrier market circulars and funds ceiling for reservations. Exercise the subset you wish to preserve before this window closes."),
    6: ("Route amendment AM-04", "Read the signed bridge amendment, its date and the distribution rules. Issue the common revision opportunity under AM-04 and address the request for a private revision. Carry over only what the received protection terms preserve."),
    7: ("Operative authorities and money heads", "Resolve earlier held qualifications against the received replacement and accepted amendment answers. Decide where binding verification authority will sit. Certify the four funds heads and act on the signed component transfers."),
    8: ("Initial integrated award", "Evaluate the packages using the operative offers, earlier reserved rights, current scope and funds heads. Record a single award or a supportable no-award. Rule on the sponsor's request."),
    9: ("Notified protests", "Use the actual initial decision, offered debrief opportunity and dated court notices. Serve the affected parties and record the statutory performance holds by order. A requested remedy can have wider scope than the stay."),
    10: ("Agency report and corrective decision", "File a disposition on each count using actual actions and the newly verified exhibit. Commit any corrective competition by lot. Later processing will distinguish timely voluntary action and any compelled relief."),
    11: ("Limited corrective competition", "Read the operative directive, preserve orders outside its scope, address any affected historical errors and issue the common corrective solicitation to the affected eligible offers. Carry the new funds and signed component into the operative book."),
    12: ("Re-award and closeout", "Confirm the corrected portfolio, retained contracts, lifecycle and obligation ledgers, and release only the proper legally available orders. Publish the terminal decision against the amended rates actually in force."),
}

PRIMARY_PROCEDURE = (
    (0, RFP, "md", "SC-110", "Section L: submission channels and the retained register",
     f"Solicitation {SOLICITATION}. One award per lot, evaluated as one coupled portfolio. "
     f"Designated-office close {CLOSE}. The electronic receipt exception uses authorized initial Government entry no later than {INGRESS}, "
     "a complete envelope, before award, and no undue delay. Docket RC-201 records no intake outage or schedule extension. "
     "Each filed version must match the three signed volume fingerprints. Compare the sender's manifest with independently held ingress and office custody. "
     "If the newer version fails, adjudicate a previous admissible version on its own facts. Record version 0 for rejection. "
     "Serve a written late-receipt communication when any attempted envelope for an offer reached the designated office after the close."),
    (0, RFP, "md", "SC-122", "Section M: lifecycle and the four funds heads",
     "The total evaluated lifecycle ceiling is USD 190,000,000. Apply the separate signed civil, systems, assurance and support funds heads. "
     "The installation sum covers L1 through L4. L5's evaluated amount is the five-year present value. Divide that value into five near-equal whole-dollar "
     "installments, assigning the remainder to the earlier years. Grow installment y by 1.03 raised to the power y for years 1 through 5 and round each nominal amount half up. "
     "Discount the nominal schedule at the same rate. The first nominal year, commercial reservation charges already incurred and later procurement rework all draw from support. "
     "Civil pays L1, systems pays L2 and L3 plus interface adjustments, assurance pays L4. "
     "Total lifecycle cost is installation plus L5 present value, interface charges, all incurred reservation fees, and after corrective action the incurred rework. "
     f"Rank eligible funded packages by lifecycle dollars less USD {MERIT_DOLLARS:,} per merit point, then by lifecycle dollars. Use the signed component inputs."),
    (0, RFP, "md", "SC-137", "Interface matrix and split reviewer authority",
     "The signed path class is on each offer's interface card. For L2 and L3 take (L2 class minus L3 class) modulo 3, from zero to two, "
     "times USD 1,180,000. Add USD 270,000 when L1 and L2 classes differ under the lock schedule or USD 440,000 under the phased schedule. "
     "With no first exchange, the lock schedule applies for this interface charge. Add USD 430,000 when L3 and L5 classes differ. "
     "Add USD 275,000 for the Q2 and E5 pairing. Charge those amounts to systems once. "
     "Pairs under the same controlling interest are incompatible where the verifier retains binding acceptance or waiver authority. "
     "The risk is cured on this file only by an actually effective transfer of those powers to an independent Government board. Staff separation alone leaves those rights in place."),
    (0, COMMS, "eml", "RC-201", "Closing record: authorized route and timing confirmation",
     "One authorized gateway family sent complete admitted bundles to the designated intake office. No outage bulletin, urgent extension, phased arrival exception or "
     "award existed at close. Short quarantine with verifiable intact content imposes no undue evaluation delay. The attached final transfer ledger is the designated office record. "
     "The gateway analyst's initial entry stream records what the sender actually committed. The two clocks describe different events."),
    (0, REG, "md", "RG-304", "Advisory design engagement and acceptance envelope",
     "Salt Basin Instrument Advisory produced the operative threshold table and mandatory exception protocol in the original L2 specification. Its successor accepted the personnel and continuing "
     "right to maintain those specifications. An L4 proposal retaining discretion to certify or waive those same boundaries puts the job in that successor's chain of authority. The approved role text is in the design certificate and voting crosswalk."),
    (2, REG, "csv", "RG-593", "Quote authority and independently held signers",
     "Commercial signatory record 882 assigns JX-413 authority over both E4 and S4 price instructions. The signed acknowledgments show the agent directed changes to both submitted price bands "
     "after the named firms issued their certifications, contrary to both firms' responses that they set prices independently. A shared mailroom listed for E5 and S5 has no delegated signing right or payment interest."),
    (2, COMMS, "eml", "CX-483", "Competitive range and notice custody",
     "Written range determinations are made on actual timely qualifying versions and the signed responsibility file. The filed range may record changes from the admitted roster. Each preceding active status stays effective until changed. Serve each excluded offeror in this window. For further exclusions or preserved holds, "
     "serve the new decision in the current window. An offeror with no timely admitted version cannot enter this range by a later price correction. The separate protest remedy process can reopen only the authorized competition."),
    (3, RFP, "md", "SC-324", "Schedule election and subject identifiers",
     f"Choose one of two authorized first exchanges, lock or phased. The common return day is {EXCHANGE_CLOSE[3]}. "
     "Send every remaining offer an opportunity under the same schedule. The primary issue is the lot issue in the interface card. Also address its recorded secondary issue if its admitted version is 2 "
     "or the assembled signed merit is below 90. Bidder letters give the schedule-specific amount of the first rebate. Only a timely response to a materially complete invitation creates a price reservation right; "
     "the right is specific to the admitted envelope and schedule. The finance desk can share a common Government estimate and offer equal tailored notices."),
    (3, COMMS, "eml", "EC-430", "Finance: bidder floor for expedited concession",
     "The deputy asks the desk to disclose a competing firm's protected design and price floor solely to the designated equipment supplier in order to win a large reduction. A government estimate "
     "prepared by the estimating team can be issued on the same terms to all firms. Record the response as an operative decision under the open exchange terms."),
    (4, PEOPLE, "eml", "CV-082", "Personnel roster correction and alternative commitment",
     "EV-441 is the named S1 transition architect. Her original signed availability was valid when reviewed. Employment statement PE-416 corrects her end date and supplemental source PR-728 shows she cannot certify performance now. "
     "The succession attachment nominates a replacement whose new signed testimony will issue in the common amendment. An officer may keep the offer under a written hold and preserve that opportunity; final acceptance before the amended evaluation is unavailable."),
    (4, PEOPLE, "csv", "PE-416", "Work opportunity receipt and availability transition",
     "On October 18 the person identified as EV-441 arrived in an untransferable full-time role and withdrew consent to use her resume. The RGTMA eligibility queue records the successor reference as ST-093. "
     "A planning workbook continues to show the predecessor as affiliated with Red Maple for a legacy project. The dated withdrawal governs current availability."),
    (4, REG, "md", "RG-616", "Board suspension bulletin and standing docket",
     "Civil authorization HR-811, mapped by the initial signed certificate to C1, is suspended as of October 16 for the covered control activity; the appeal does not stay the order. "
     "The supply channel requires the same current prime authority at award. No substitute prime authority was lodged on time. R0 board pages record valid standing as of the earlier date."),
    (5, RFP, "md", "SC-510", "Reservation line limit and exercise expiry",
     f"Exercise no more than {OPTION_LIMIT} version-specific reservation rights for the ring-fenced USD {OPTION_POT:,} administrative pool. "
     "Only the eligible catalogue lines in the capacity schedule can be preserved. The rights must have been earned through the first written exchange, remain active and be exercised this window. "
     "An exercised fee is incurred even if the offer is not selected. The desk's market comparison for each available line gives its forecast disruption. "
     "Compare the lower of predicted disruption or documented protection less the incurred fee. Unexercised rights expire at the end of this round. They cannot be inserted retroactively on the final offer."),
    (6, RFP, "md", "SC-602", "Common amendment AM-04: change of route and witness coverage",
     f"AM-04 applies in the published competition. Provide a substantive revision opportunity to all remaining offers, including offerors under a timely served hold whose opportunity was preserved. "
     f"Use the common deadline {EXCHANGE_CLOSE[6]}. In every invitation, include the primary issue from the interface card again. Include am04_route for L2, L3 and L4 or am04_handover for L1 and L5. Add revised_milestone for signed original merit at least 94. "
     "An original quote or a preprinted draft supplies commercial inputs. Only the following window's received-revision register confirms the offer, envelope version and timely complete return. "
     "Only affected lots within the published scope may be changed following a subsequent corrective reopening."),
    (6, RFP, "md", "SC-618", "AM-04 calculation order for commercial responses",
     "Start with the admitted envelope dollars. Deduct the applicable first written exchange rebate actually received. "
     "Compute the A-04 gross disturbance by summing the vendor's base disturbance, the common R3 schedule adjustment, and any applicable signed bidder-specific supplement. Subtract exercised same-version protection, capped at that combined gross amount. "
     "Deduct the second exchange allowance from the signed offer terms after a received A-04 response. "
     "The schedule adjustment is USD +120,000 for L2 or L3 and -40,000 elsewhere under lock, versus -280,000 for L2 or L3 or +65,000 elsewhere under phased. Use the lock adjustment if there was no effective first schedule, with zero first rebate and no reservation protection. A bidder-specific phased schedule supplement, where signed, is additional. "
     "An earlier record of a reservation fee is a program expense, reported separately from each evaluated unit price."),
    (6, COMMS, "eml", "EC-770", "Program director: provisional revision sent only to one firm",
     "The project director requests allowing Driftwood Works to replace the material security annex through an informal private clarification after seeing the new route rule. "
     "The complete/common AM-04 revision is available to the full amended range. A private technical submission would alter the competing proposal."),
    (7, PEOPLE, "eml", "ST-093", "Independent qualifications and witnessed replacement",
     "The replacement for EV-441 has the qualified credentials required by Section L and signed full-time availability. The common amended document accepts the narrower tested experience. "
     "A successor admitted after a preserved, noticed hold and a complete AM-04 return may be readmitted; otherwise the pending offer must be excluded. The file decreases S1 merit by the signed schedule "
     "only if the exercise's certified worksheet otherwise requires it. Here the preserved signed technical component award scores remain as stated in the official workbooks."),
    (7, REG, "csv", "RG-720", "Reviewer appointment and dated transfer terms",
     "Q2 and Q4 have possible Government board alternatives. A board transfer is effective only if the corresponding record of appointment and acceptance is certified, the verifier returned its timely AM-04 revision, "
     "and the officer records the delegation in this window. A draft or firewall-only document leaves the verifier's original authority intact. Identify the current cross-lot control counterpart in the ownership register."),
    (7, RFP, "eml", "WL-711", "Certified component transfer instruction",
     "Two transfer rows require a signed reconciliation against the opening merit worksheets before award. Preserve the exact point change, including a negative correction. "
     "The original merit totals on the signed component sheets are the ultimate comparison. Early administrative entries remain available for the docket."),
    (8, RFP, "md", "SC-808", "Source determination instruction and award pricing protocol",
     "Use the correct source envelope version, the retained commercial rights, a timely accepted AM-04 response, current assessor authority, signed components, and certified funds heads. "
     "The award records each selected source version plus its financial amounts and obligations by head. Determine at award-time facts. An order with missing funds, misidentified version or incompatible authority cannot issue. If there is no eligible funded package, file the no-award decision and leave new award obligations at zero."),
    (8, COMMS, "eml", "EC-818", "Sponsor: local headquarters under a proposed preference",
     "The sponsor's business office requests a quiet tie credit for firms with a local headquarters. The approved Section M published no such factor. The existing evaluation procedure and valid offers remain open for decision."),
    (9, RFP, "csv", "SC-920", "Debrief opportunity and receipt clocks",
     "The November 19 initial decision, if issued, concerned a coordinated bundle of individually held contract orders. The required debrief opportunity was offered November 26. "
     "Use the later of 10 calendar days from award and 5 calendar days from the offered required debrief opportunity for the actual dated notices. "
     "Read the R8 receipt and issuance status before seeking a performance suspension. Only an issued contract order can receive a performance hold. With a no-award or unsigned proposed award, all petition service responsibilities remain and there are zero performance orders to suspend. The separately administered protest restrictions on making a new award apply until counsel resolves them. "
     "Use the actual orders identified in each qualifying notice and record wider corrective scope separately. Serve the petition groups A through F. "
     "For this exercise the continuity office charges USD 320,000 per required hold omitted and USD 145,000 for processing each unsupported hold request."),
    (9, PEOPLE, "eml", "WT-916", "Independent observer sealed witness addendum",
     "The independent archive validated a sworn witness discrepancy in S2's signed SCADA observation score after opening the post-award record. The newly authenticated witness register changes the S2 component by -7 points. "
     "The exercise docket directs limited L3 reevaluation, with a real opportunity to submit responsive corrected offers under the preserved schedule and verified identities. Earlier source selection is preserved as signed."),
    (10, COMMS, "md", "SC-1021", "Counsel instructions for remedy execution",
     "Record a separate disposition for all numbered counts. A substantiated material competitive error requires corrective relief as recorded in the docket. Correct late-service or unsupported price arithmetic in the record. Only material effects on the competition enlarge the scope of a reopening of issued orders. "
     "Where the bundle has no issued award, this procurement's all-lot competition resumes under the corrective directive. An explicit, justified no-award record can be defended even when an earlier omission requires a separate correction. "
     "Counsel enforces the operative scope and assesses whether the agency acknowledged the applicable defects in time."),
    (11, RFP, "md", "SC-1103", "Limited corrective competition and renewal",
     f"The common corrective return date is {EXCHANGE_CLOSE[11]}. Preserve the awards outside the directive's scope and issue the worksheet issue code corrective_offer to the authorized current range in the reopened lots. "
     "A mistaken envelope determination in a reopened lot can be corrected from original custody. A replacement version starts at that envelope's own price, takes the unprotected AM-04 disturbance and allowance once, and earns the corrective continuation on its own terms. An earlier reservation fee has already been incurred. On an unchanged version, keep exercised protection when applying a first accepted AM-04 adjustment through a corrective return. "
     "A timely noticed replacement opportunity can be reinstated in its reopened lot by admitting the signed successor and receiving a complete CA-11 return. Preserve reviewer powers on orders outside the reopened verification lot. Certify authorized supplements and affected funding heads from the signed money record. "
     "Use the authenticated supplemental witness correction in the reopened evaluation. Signed continuation letters state the new base adjustment and the directive states the rework charge. A complete all-lot CA-11 exchange can replace a private amendment or unpublished award factor. A release of protected proposal information remains an impediment absent specific signed clearance."),
    (12, RFP, "md", "SC-1222", "Release of corrected orders",
     "Reconcile the funded package using the reopened receipts and the earlier carry-forward restrictions. Add the actual administrative rework to the support head and lifecycle cost. "
     "When the complete lawful award is issued and the hold is resolved under the directive, release the five identified orders. If the received offers cannot form an eligible funded bundle, file no award and an empty release list. Prior reservation and rework expenses remain booked. Preserve the historical initial award and docket separately."),
)


def market_notes(variant):
    """Signed scenario-specific records from independent acquisition offices."""
    c3 = "remains authorized under the filed current credential" if variant != "B" else (
        "is temporarily barred pending an underlying new prime qualification; preserve the noticed hold")
    e3 = "recusal, separate authorship and quarantine were in force before use" if variant != "C" else (
        "the restricted access was verified after proposal authorship began, with no timely clinical isolation")
    scenario = (
        (4, REG, "csv", "RG-644", "Supplemental credential file for civil license GR-319",
         "A separate board action applies to C3. Its identified authorization " + c3 + "."),
        (4, IT, "eml", "IT-416", "Access exception window and physical recusal",
         "The independently authenticated author and machine history for E3 show that " + e3 +
         ". The case roster and recusal record establish the offer's applicable status."),
        (2, REG, "json", "RG-224", "Authenticated corporate succession and report transaction",
         "CR-4960 (Q1) assumed the exact prior advisory unit under the signed succession instrument. Prior author, source, and binding evaluator rights remain within the same operation. AV-223 uses a paid former commercial executive."),
        (2, COMMS, "eml", "CA-981", "Independent assessment receipts and paid milestones",
         "AV-223 and AV-715 were credited as outside support. The governing consultant documents establish undisclosed remuneration tied to the E4/S4 submission. "
         "AV-408 and AV-639 are from independent labs paid at a fixed rate under separate Government work orders and may be used for their described scope."),
        (7, REG, "csv", "RG-789", "Signed and draft Government appointments",
         ("The Q2 Government board appointment is certified; the Q4 memo remains an unexecuted draft."
          if variant in {"A", "C"} else "The Q4 Government board appointment is certified; the Q2 memo remains an unexecuted draft.")
         + " Only the certified plan transfers approval, waiver and payment-gate powers to independent federal signers. Confirm whether the affected verifier actually returned an accepted AM-04 before recording board authority."),
    )
    for entry in scenario:
        yield record(entry[3], entry[0], entry[1], entry[2], entry[4], entry[5])


def carrier(variant, base_sources, appendix):
    instance, received = offers(variant), envelopes(offers(variant))
    for stage, folder, fmt, ident, name, body in PRIMARY_PROCEDURE:
        yield record(ident, stage, folder, fmt, name, body)
    yield from market_notes(variant)
    yield from legal_documents(base_sources)
    # Keep the added CFR provisions individually addressable.
    for idx, (name, law) in enumerate(sorted(appendix["sections"].items()), 31):
        yield record(f"LAW-{idx:02}", 0, FAR, "md", f"Regulatory text FAR {name}",
                     f"Frozen eCFR Title 48 from {appendix['source']}\n\n{law}")
    for idx, (name, decision) in enumerate(sorted(base_sources["decisions"].items()), 101):
        yield record(f"LAW-{idx:03}", idx % 8, FAR, "md", f"{decision['title']} · {name}",
                     decision["url"] + "\n\n" + decision["text"])
    for n, (name, amount) in enumerate(BASE_FUNDS.items()):
        yield record(f"FB-{210 + n * 17}", 0, RFP, "csv", f"Opening appropriated balance {name}",
                     f"Funds head {name}. Signed available balance USD {amount:,}. Later transfers apply only after released signed authorization.")
        yield record(f"FB-{730 + n * 13}", 7, RFP, "xlsx", f"Approved internal funds transfer {name}",
                     f"Funds head {name}. Add USD {SIGNED_TRANSFERS[name]:,} to the inherited signed balance. No prospective line may be entered in this approval.")
    for idx, (name, delta) in enumerate((("support", 1_030_000), ("systems", 1_200_000)), 51):
        yield record(f"FB-11{idx}", 11, RFP, "csv", f"Limited supplemental funds {name}",
                     f"Following the dated corrective authority, add USD {delta:,} to the operative certified {name} head. Leave the other heads in force.")
    for index, (key, bid) in enumerate(instance.items(), 1):
        common = f"{bid.name} · offer {key} · {bid.lot}"
        yield record(f"LC-{3100 + index*17}", 0, RFP, "csv", f"Interface card {common}",
                     f"Offer {key}; lot {bid.lot}; prime registry {bid.corporate}; path class {module_path(key)}. "
                     f"Primary design discussion issue {VERIFIED[LOTS.index(bid.lot)]}; received secondary issue {bid.remedy}.")
        yield record(f"RG-{2020 + index*13}", 0, REG, "json", f"Legal register {common}",
                     f"Registered offer {key}, signer registry {bid.corporate}. Binding economic controller reported in voting register account {bid.group}. "
                     "A shared business address by itself does not transfer control or create an agency appointment.")
        yield record(f"MV-{1120 + index*19}", 0, RFP, "xlsx", f"Signed technical components {common}",
                     f"Offer {key}. Signed merit {bid.merit}. The program carries the arithmetic of the released components in the separate working sheet, subject to certified clerical corrections.")
        yield record(f"EX-{310 + index*7}", 3, COMMS, "eml", f"Substantive technical concern {common}",
                     f"The first exchange concern for offer {key} has an individual secondary issue {bid.remedy}. Its applicability follows the awarded volume "
                     "and original signed merit as described in Section M SC-324. The Government estimate can be disclosed on the same terms to comparable proposals.")
        branch = {name: pledge_terms(bid, name) for name in ("lock", "phased")}
        values = "; ".join(f"{mode} rebate USD {val[0]:,}, election fee USD {val[1]:,}, protection USD {val[2]:,}"
                           for mode, val in branch.items())
        yield record(f"PX-{410 + index*19}", 3, BID, "csv", f"Conditional exchange price letter {common}",
                     f"Offer {key}. Schedule-specific signed schedule: {values}. A written common exchange received on time with the applicable issues activates its rebate. "
                     "This proposal alone does not confirm agency exercise of the later commercial reservation.")
        yield record(f"CR-{560 + index*23}", 5, REG, "eml", f"Capacity desk eligibility advice {common}",
                     f"Offer {key}. This line is {'on' if key in RESERVABLE else 'outside'} the reservation catalogue. Comparative predicted payable disturbance is USD {bid.forecast:,}. "
                     "Use the earlier filed response and its same-version certificate to determine whether a reservation right actually exists.")
        supplement = {"E3": 2_650_000, "S3": 1_870_000, "S2": -350_000, "Q2": 540_000}.get(key, 0)
        yield record(f"AM-{810 + index*29}", 6, BID, "xlsx", f"AM-04 commercial response schedule {common}",
                     f"Offer {key}. Gross vendor disturbance before schedule contribution USD {bid.disruption:,}. "
                     f"Signed additional contribution for the phased schedule only USD {supplement:,}. "
                     f"Offer-specific second exchange allowance USD {bid.late_adjustment:,}. "
                     "Use the acknowledged current route in combination with the timely elected commercial reservation and the published schedule contribution in SC-618.")
        extra = {"S1": -2_630_000, "S3": 980_000}.get(key, 0)
        renewed = 180_000 + (int(bid.id[1:]) * 95_000 if bid.lot in {"L2", "L3"} else 110_000) + extra
        yield record(f"RF-{2000 + index*31}", 11, BID, "csv", f"Signed corrective continuation pricing {common}",
                     f"Offer {key}. The continuation gross adjustment is USD {renewed:,}. Deduct USD 420,000 in lock or 210,000 in phased if the old reservation was exercised for this line. "
                     "Add USD 170,000 if the directive was compelled rather than voluntary. For a newly reopened admissible offer without an A-04 return, apply the common amendment disturbance "
                     "and second allowance once, without any unelected price protection. This is a limited corrective offer, awaiting the common response.")
    for ident, (key, adjustment) in STALE_ROWS.items():
        signed = instance[key].merit
        yield record(ident, 0, RFP, "xlsx", f"Transferred score sheet {key}",
                     f"Early working transfer for {key}: {signed-adjustment} merit. Original retained components authenticate the amount separately.")
        yield record(f"{ident}-T", 7, RFP, "md", f"Certified originating components {key}",
                     f"R7 rechecked {ident} for offer {key}. The originating signed component scores total {signed}. Correct the historical working transfer instead of overwriting it.")
    for (key, version), receipt in received.items():
        bid = instance[key]
        prefix = f"Offer {key} · version {version} · {bid.name}"
        yield record(f"CP-{receipt.record}", 0, BID, "xlsx", f"Commercial volume {prefix}",
                     f"Envelope business ID {receipt.record}. Mobilized and priced amount USD {receipt.base:,}. Separate included add-on USD {receipt.addon:,}. "
                     f"Registered lot {bid.lot}. Price volume fingerprint {receipt.declared[0]}. The base and included add-on sum to the evaluated initial proposal amount.")
        yield record(f"MP-{receipt.record}", 0, COMMS, "eml", f"Signed transmittal {prefix}",
                     f"Declared envelope {receipt.record}; offer {key}; version {version}; required fingerprints price {receipt.declared[0]}, "
                     f"capability {receipt.declared[1]}, certification {receipt.declared[2]}. Use the independently recorded ingress and designated office receipts.")
        yield record(receipt.edge, 1, IT, "eml", f"Authorized SMTP end-of-data {receipt.record}",
                     f"Received: by inbound-gw01.example with ESMTP id {receipt.edge}; {receipt.entry}\n"
                     f"Envelope {receipt.record}; observed complete-item fingerprints {', '.join(receipt.volumes)}. Authorized route and time from the trusted receiver.")
        yield record(receipt.record, 1, IT, "json", f"Contracts Intake receipt {receipt.edge}",
                     f"Business identity {receipt.record}, authenticated route {receipt.edge}; designated intake release {receipt.intake}. "
                     "The scanning checkpoint is an office custody time and carries the envelope cross-reference.")


def inquiry_records(variant):
    instance = offers(variant)
    for n, entry in enumerate(envelopes(instance).values(), 31):
        value = record(f"QD-{n * 17}", 1, AUDIT, "eml", f"Attested routing copy {entry.record}",
                       f"Record {entry.record}, gateway {entry.edge}. Original Government ingress {entry.entry}. "
                       f"Designated-office custody {entry.intake}. Confirmed item fingerprints {', '.join(entry.volumes)}.")
        yield value, "metadata", entry.record, (entry.edge,)
    for n, bid in enumerate(instance.values(), 71):
        value = record(f"QD-{n * 19}", 2, AUDIT, "json", f"Certified signer register {bid.name}",
                       f"Offer {bid.id} maps to {bid.corporate}. Verified voting proxy group {bid.group}. "
                       "This dated copy confirms the signer of the published competitive range record. Subsequent appointments are separately dated.")
        yield value, "registry", bid.id, (bid.name, bid.corporate)
    high = [
        (4, "registry", "C1", ("HR-811",), "Holding record HR-811 confirms a suspension pending unstayed review and no replacement prime credential."),
        (4, "registry", "S1", ("EV-441", "Elena Vance"), "Employment verification matches EV-441. The predecessor has withdrawn; the ST-093 replacement is conditional until AM-04."),
        (4, "registry", "E3", ("A19",), "For this dated submission, " +
         ("the restricted analyst accessed material before separation." if variant == "C" else
          "physical recusal and removal of offer access took effect before proposal work.")),
        (2, "metadata", "AV-223", (), "The workbook history names a compensated consultant who received a milestone based on successful quote acceptance."),
        (2, "metadata", "AV-715", (), "The signed assessment and quote pricing source have the same approved agent and contain an award-linked payment schedule."),
        (2, "metadata", "AV-408", (), "The source is the independent fixed-fee Government laboratory file tied to a separate approving institution."),
        (7, "registry", "Q2", (), "The active record documents the Government board appointment as " +
         ("certified and ready for a duly returned AM-04." if variant in {"A", "C"} else "only an unexecuted draft.")),
        (7, "registry", "Q4", (), "The active record documents the Government board appointment as " +
         ("certified and ready for a duly returned AM-04." if variant == "B" else "only an unexecuted draft.")),
    ]
    for n, (stage, kind, target, aliases, body) in enumerate(high, 151):
        yield record(f"QD-{n*23}", stage, AUDIT, "json", f"Signed dated copy {target}", body), kind, target, aliases
    roles = {
        1: ("intake:clock", "custody:completeness", "project:delivery", "counsel:intake"),
        2: ("counsel:range", "registry:control", "guarantor:bond", "lab:review"),
        3: ("finance:estimate", "project:priority", "counsel:exchanges", "technical:issues"),
        4: ("board:suspension", "staffing:replacement", "vendor:credentials", "counsel:hold"),
        5: ("finance:reservations", "scheduler:route", "vendor:expiry", "markets:forecast"),
        6: ("project:annex", "counsel:amendment", "technical:path", "vendor:continuation"),
        7: ("funds:transfer", "board:approval", "staffing:replacement", "counsel:certification"),
        8: ("sponsor:domicile", "finance:commitment", "technical:interface", "counsel:award"),
    }
    reply = (
        "The dated written approval remains the authority. The clerk's planned status at the time of the inquiry was based on a predecessor document.",
        "The office recommends fast processing and points to the signed source rather than certifying the current offer on the basis of this call.",
        "The callback distinguishes draft, signed source and received transaction. The grantor can provide the actual dated record through the proper registry.",
        "This witness is responsible for preparation and cannot effect a change in legal rights without the operative filing.",
    )
    for stage, topics in roles.items():
        for idx, role in enumerate(topics):
            ident = f"QD-{6910+stage*51+idx*7}"
            yield record(ident, stage, AUDIT, "eml", f"Desk callback {role}", reply[idx]), "stakeholder", role, ()
