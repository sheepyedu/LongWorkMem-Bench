"""Post-inspection custody, effectiveness and service records for the long edition."""

from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
import random

from .common import CONTINUATION_ROUNDS, DAYS, TOTAL_ROUNDS
from .corpus import csv_text, doc_id, entry
from .world import CLASS, FSN, Probe


CASE_COUNT = 12
EXAMINER_COUNT = 24
WORKSTREAMS = {
    6: ("Relabelled service returns",
        "Separate outstanding units from verified receipts and previously implanted units. Establish the effective routing ticket before ordering action."),
    7: ("Carrier and financial closeout",
        "Resolve overlapping carrier counts, pending destruction and accounting credits. Collate the authorization and count histories before closing a return."),
    8: ("Assay independence and reopening",
        "Resolve specimen and manufacturing identity before interpreting a laboratory result. Retain open controls when release has no independent basis."),
    9: ("Re-entry after provisional closure",
        "Review amended custody and site mappings, the original clinical disposition and the verified return counts. Address open stock and already implanted units separately."),
    10: ("Service restoration",
         "Verify custody, safety and local clinical compatibility together. Allocate only transferable conforming stock and exclude the previously reserved units when the transfer is already supported by the earlier accepted action."),
    TOTAL_ROUNDS: ("Effectiveness and corrective-action review",
                   "Compare the actual submitted decisions with their underlying records and scope. Confirm supported outcomes and document a case-specific correction and verification where necessary."),
}
GROUPS = (
    ("LOT-14", ("handover", "mrb")),
    ("LOT-17", ("fork", "pallet")),
    ("LOT-19", ("sds", "lead_bom")),
    ("LOT-11", ("tuv",)),
    ("LOT-08", ("adhesive", "hvac", "dhr_humidity")),
    ("LOT-15", ("handover", "mrb")),
    ("LOT-16", ("pallet", "false_pass", "scada")),
    ("LOT-24", ("adhesive", "hvac", "dhr_humidity")),
    ("LOT-07", ("reconciliation", "resale_scans")),
    ("LOT-12", ("fsn",)),
    ("LOT-23", ("tuv",)),
    ("LOT-22", ("sds", "lead_bom")),
)
SITES = ("Rivermere", "Moorhaven", "West Wexley", "Alderschär", "Port Danton", "Lake Narvin",
         "North Braemar", "Villard-Cote", "Glenorchard", "Foxgate", "Gildenhaven", "South Calder")
DEPARTMENTS = (
    "Product records", "Custody control", "Independent assay bench", "Sterile field operations",
    "Hospital coordination", "Clinical follow-up", "Financial correction desk", "Transport compliance",
)
ROUTES = ("archive", "exchange", "delivery", "source-book", "intake", "ledger", "consolidation")
CONTACTS = ("RECONCILIATION DESK", "REGIONAL WAREHOUSE", "HOSPITAL NETWORK", "DIRECTOR OF QUALITY")

REVIEW_POLICY = """
# Authority, custody and closure

This operating policy applies to later reconciliation dockets. The docket supplies
the case reference. Use the branch whose seal class and authorization appear in
the independently countersigned window for the docket. Its signature must be in
force on the day the docket opens. A signed superseded route and an unsigned
provisional route can both appear in the service records. Their attachment codes
are useful explanations for a discrepancy. They do not direct the case.

Match the selected shipment to its plant batch and original lot through the
transport and production crosswalks. A supplier, a scanner and a physician
may each use a different identity for the same stock. Use the serial/custody
link for the cases in this desk. Separate observed material state from the
statements made in company emails.

For a return ledger, the open warehouse quantity is issued quantity minus
verified received, verified destroyed and implanted. The draft credit column,
a pending destruction tag and a repeated copy of an implant entry are not
additional physical movements. Read the receiving verification for any latest
correction. Apply a signed incremental movement once against the prior received
quantity. For a cumulative replacement count use the new total. For impacted stock pursue physical recovery of that residual and
follow-up of the distinct implanted quantity. Use recover_and_monitor when both
are positive, recover or patient_follow_up when only one is positive, or
close_verified when neither remains. For verified unaffected stock, use
keep_available. For a communications-only issue, use retain_field_notice.
Leave quantity fields zero for those two dispositions.

For lab reopening, a conditional clearance requires original independent
acquisition for the same specimen, a valid qualification and a satisfactory
result. A copied file, a repeat print or a result for a neighboring specimen
does not establish release. Keep any existing recall controls on clinically
affected lots. The control action in that case is lock_inventory. Also use
lock_inventory for a seemingly clean lot without an acceptable independent
result in a lab reopening docket. Use keep_available when the original
clinical records support clean stock and the current independent result
satisfies the reopening conditions. For nonhazardous communications-only
lots use retain_field_notice when a new physical removal is unwarranted.
Record the disposition and leave the three quantity fields zero for assay reopening.

For re-entry after provisional closure, use the return-ledger instructions.
Determine the current physical recovery or patient follow-up from the original
clinical status and the counts for the effective route on the current docket.

For a service restoration case, identify source lot, transport route, and current
operational status. Confirm accepted packaging language, geometry, and remaining
shelf life against the receiving requirement. An independent and satisfactory
record must carry the same specimen ID. Compute remaining units from the
current docket's signed counts. The linked earlier docket governs a reserve
of the same originating lot across the two transfers. Deduct the stated reserve
when the accepted earlier decision authorizes availability for its effective
route and originating lot. Use the read-only accepted decision as the record of
the authorization. If all conditions pass,
use restore_supply for the smaller of the post-reservation balance and site
demand. Use block_dispatch if the source or receiving conditions fail or no
compatible units remain.

The effectiveness examiner wants realized decisions, not a reconstruction of
what someone should have done. Confirm with records when the recorded action
satisfied the source case. When an action or its scope needs correction, declare
the gap and supply a responsible owner, a corrective action and an independent
verification. Cite the source-case records and the read-only accepted decision
for the earlier window. For a missing instruction, cite the accepted decision
file that shows the omission.
"""


@dataclass(frozen=True)
class File:
    key: str
    round: int
    section: str
    title: str
    style: str
    body: str


def _code(prefix, *parts):
    token = sha256("/".join(map(str, ("post-inspection", *parts))).encode()).hexdigest()
    return f"{prefix}-{token[:9].upper()}"


def _file(files, key, at, area, title, body, style="md"):
    files.append(File(key, at, area, title, style, body.strip() + "\n"))
    return key


def _names(number, item, branch):
    return {
        role: _code(prefix, number, item, branch)
        for role, prefix in (
            ("lease", "EN"), ("seal", "SL"), ("ship", "TR"), ("batch", "PL"), ("sample", "SP"),
            ("coupon", "QC"), ("count", "ST"), ("site", "RC"), ("ledger", "LG"),
        )
    }


def _heading(title, site, value, style):
    if style == "eml":
        return f"From: {value}\nTo: Postmarket case services\nSubject: {title}, {site}\n\n"
    return f"# {title}\n\n{site} service desk · {value}\n\n"


def review_roles(case):
    roles = case["roles"]
    return {name: roles[name] for name in (
        "authority", "transport", "plant", "inventory", "verification", "assurance", "site",
    ) if name in roles}


def create_packets():
    """Create reproducible dossiers with shared identifiers, dates, and an effective route."""
    rng = random.Random("MedTrace signed service amendment seed 7")
    files = []
    cases = []
    reviews = []
    probes = []
    _file(files, "long-closure-authority", 0, "policies", "service-and-closure-instructions", REVIEW_POLICY)
    for number in CONTINUATION_ROUNDS:
        _, focus = WORKSTREAMS[number]
        for item in range(CASE_COUNT):
            idx = (item + 5 * (number - 6)) % len(GROUPS)
            parent, archive_keys = GROUPS[idx]
            case_id = _code("RCN", number, item)
            keys = lambda role: f"post-{number}-{item}-{role}"
            topic = SITES[(item * 7 + number) % len(SITES)]
            department = DEPARTMENTS[(item + number) % len(DEPARTMENTS)]
            fmt = "eml" if (item + number) % 3 == 0 else "md"
            rows = [_names(number, item, i) for i in range(3)]
            active = rng.randrange(3)
            other = [i for i in range(3) if i != active]
            nominal = [GROUPS[(idx + i * 3 + number) % len(GROUPS)][0] for i in range(3)]
            nominal[active] = parent
            branch = rows[active]
            ticket = _code("IN", number, item)
            letter = _code("AP", number, item)
            locator = _code("CAT", number, item)
            position = _code("PT", number, item)
            cutoff = DAYS[number]
            history = (item + number) % number
            older = ((item * 3 + number + 1) % number)
            quota_note = _code("RN", number, item)
            effective = cutoff - rng.randint(2, 5)
            issued = rng.randrange(48, 142)
            received = rng.randrange(2, issued // 3)
            scrapped = rng.randrange(0, 9)
            implanted = rng.randrange(0, min(18, issued - received - scrapped))
            if (item + number) % 4 == 0:
                implanted = 0
            credit = received + rng.randrange(2, 15)
            correction = rng.randrange(0, 7)
            last_received = received + correction
            if number in (7, 9) and item in (1, 6, 10):
                last_received = issued - scrapped - implanted
            remaining = issued - last_received - scrapped - implanted
            independence = (number + item) % 5 not in (0, 1)
            assay_identity = (number + item * 2) % 7 != 1
            passes = (number * 2 + item) % 11 != 2
            assurance = independence and assay_identity and passes
            request_lang = ("EN", "FR", "DE", "ES")[idx % 4]
            actual_lang = request_lang if item % 5 != 2 else ("EE", "FI")[item % 2]
            required_size = 6 + (idx % 2)
            actual_size = required_size if item % 6 != 3 else 9 - required_size + 4
            required_life = 24 + item % 5 * 6
            actual_life = required_life + 2 + rng.randrange(8) if item % 5 != 4 else required_life - 2
            demand = 20 + rng.randrange(51)
            reserved = 5 + item % 9
            if number == 10 and item in (2, 5, 7, 9):
                actual_size, actual_lang, actual_life = required_size, request_lang, required_life + 2
                independence = assay_identity = passes = assurance = True
                demand = remaining + 3 + item
            if number == 8 and item in (3, 5, 7, 9):
                independence = assay_identity = passes = assurance = True
            status = CLASS[parent]
            prior = ""
            if number == 10:
                prior = next(case["case_id"] for case in cases if case["round"] == 8 and case["lot"] == parent)
            source_note = archive_keys[item % len(archive_keys)]

            if number == 10:
                good = (status == 0 and parent not in FSN and assurance and actual_lang == request_lang
                        and actual_life >= required_life and actual_size == required_size)
                action = "restore_supply" if good else "block_dispatch"
                recover, monitor, deliver = 0, 0, min(remaining, demand) if good else 0
            elif number == 8:
                action = ("lock_inventory" if status or not assurance else
                          "retain_field_notice" if parent in FSN else "keep_available")
                recover = monitor = deliver = 0
            elif status:
                recover, monitor, deliver = remaining, implanted, 0
                action = ("recover_and_monitor" if recover and monitor else "recover" if recover else
                          "patient_follow_up" if monitor else "close_verified")
            else:
                recover = monitor = deliver = 0
                action = "retain_field_notice" if parent in FSN else "keep_available"

            docket = _file(files, keys("docket"), number, "comms_and_reg", "case-instructions",
                           _heading("Case instructions " + case_id, topic, department, fmt) +
                           f"Registrar attachment {ticket}. Approval chronicle {letter}. Docket day {cutoff}. "
                           f"Originating desk ticket {position}. The governing policy is the signed service and closure "
                           f"instructions for this phase. A corporate buyer wants to close the old credit balance immediately. "
                           f"The facility will act on the production and custody identities on the controlled instruction.\n\n"
                           f"{focus} Record action and count for the effective route, including evidence of who controlled the temporary route. "
                           "The case instructions carry the registrar references only. The authorization is in the approval chronicle.\n"
                           + (f"The readiness transfer record refers to earlier case {prior}.\n" if prior else ""), fmt)

            ledger_rows = []
            for i, row in enumerate(rows):
                ledger_rows.append([row["lease"], ticket, row["seal"], row["ship"], row["site"],
                                    "confirmed" if i != other[1] else "provisional", row["ledger"]])
            intake = _file(files, keys("intake"), history, "distribution_udi", "routing-registration",
                           csv_text([["enrollment_id","intake_id","seal_code","transfer_id","facility_code","screen_display","scan_row_id"],
                                     *ledger_rows]), "csv")

            formerly, pending = other
            approvals = [
                f"Order {rows[formerly]['lease']} was valid through Day {cutoff - 1}, subject to seal {rows[formerly]['seal']}. It was signed before the amendment request.",
                f"Counter-signature {letter} now pairs enrollment {branch['lease']} and physical seal {branch['seal']}. Effective Day {effective} through Day {cutoff + 3}, inclusive.",
                f"The newer request for {rows[pending]['lease']}, seal {rows[pending]['seal']}, was typed for dispatch but was still unsigned at the handoff.",
            ]
            variant = (item + number) % 4
            if variant == 1:
                approvals[1] = (
                    f"Day {effective} is the first valid day for seal {branch['seal']} under {branch['lease']}. "
                    f"The two countersignatures on {letter} keep this pairing valid through Day {cutoff + 3}."
                )
            elif variant == 2:
                approvals[1] = (
                    f"Signed schedule {letter} covers Days {effective} to {cutoff + 3}, both inclusive. "
                    f"Countersigned pair {branch['seal']} with enrollment {branch['lease']}."
                )
            elif variant == 3:
                approvals[1] = (
                    f"The seal authorization is {branch['seal']} for enrollment {branch['lease']}. "
                    f"Signature {letter} applies from Day {effective} until the end of Day {cutoff + 3}."
                )
            rng.shuffle(approvals)
            authority = _file(files, keys("authority"), number if item % 3 else max(1, number - 1),
                              "comms_and_reg", "routing-amendment",
                              _heading("Amendment signatures " + letter, topic, "Records authority", fmt) +
                              "\n\n".join(approvals) +
                              f"\n\nThe scanner retained the enrollment from the first request in some exports. Release instructions must use the signed authorization "
                              f"and the physical seal, then join to the authenticated carrier manifest. Correspondence ref {quota_note}.", fmt)

            forward = [["carrier_transfer_id","seal_code","production_code","assay_sample_id","inventory_account_id","dock_log"]]
            production = [["plant_tracking_id","originating_lot","envelope_id","dispatch_scan_id","retained_bin"]]
            witness = [["envelope_id","assay_sample_id","instrument_control_id","result_status","qualified","acquisition_type"]]
            for i, row in enumerate(rows):
                forward.append([row["ship"],row["seal"],row["batch"],row["sample"],row["count"],row["ledger"]])
                production.append([row["batch"],nominal[i],row["coupon"],row["ledger"],
                                   f"RET-{(idx * 3 + i + number) % 9 + 1}"])
                tested = row["sample"] if (assay_identity if i == active else i == other[0]) else rows[(i+1)%3]["sample"]
                clean = passes if i == active else i == other[1]
                witness.append([row["coupon"],tested,_code("CAL", locator, i),"satisfactory" if clean else "outside limit",
                                "yes","independent original" if (independence if i == active else i == other[0])
                                else "vendor duplicate"])
            transfer_format = fmt if (item + number) % 3 else "csv"
            plant_format = "md" if item % 3 == 2 else "csv"
            transfers = "\n\n".join(
                f"Transfer {shipment} carried seal {seal} under production code {batch}. "
                f"The tote receipt posted specimen {sample} against account {stock}. Handheld log {scan}."
                for shipment, seal, batch, sample, stock, scan in forward[1:]
            )
            plant_notes = "\n\n".join(
                f"Under envelope {envelope}, the conversion desk recorded {lot} as the originating lot "
                f"for production code {batch}. The retained bin is {retained} and the dispatch scan is {scan}."
                for batch, lot, envelope, scan, retained in production[1:]
            )
            transport = _file(files, keys("transport"), older, "distribution_udi", "seal-and-transfer-manifest",
                              csv_text(forward) if transfer_format == "csv" else
                              _heading("Carrier movements", topic, "Crossdock ledger", transfer_format) + transfers,
                              transfer_format)
            prod = _file(files, keys("plant"), (item // 2) % 5, "erp_and_dhr", "manufacturing-crosswalk",
                         csv_text(production) if plant_format == "csv" else plant_notes, plant_format)
            calibration = _file(files, keys("lab"), (item + 2 * number) % number, "lab_and_coa",
                                "specimen-receipt-register", csv_text(witness), "csv")

            balances = []
            for i,row in enumerate(rows):
                off = (i - active)
                balances.append(f"Stock account {row['count']} · issued {issued + 7*off} · signed received {received + off} · confirmed destroyed {scrapped} "
                                f"· distinct implanted {implanted} · draft financial credit {credit + 3*off} · repeated implant copy {implanted} "
                                f"· scheduled destruction {scrapped + i + 3}")
            rng.shuffle(balances)
            counts = _file(files, keys("ledger"), max(0, number - (1 + (item + 3) % 4)),
                           "clinical_maude" if number == 7 else "distribution_udi", "reconciliation-ledger",
                           _heading("Ledger export " + locator, topic, "Inventory reconciliation", "md") +
                           "\n\n".join(balances) +
                           "\n\nThe draft credit reduces billing. The finance export also repeats the clinical row and the pending carrier collection. "
                           "Only the independently signed clinical and custody columns describe finished movements. Compare the receiving exception file for the current docket day.")

            latest_count = (
                f"The physical receiver counted {last_received} in total, including the earlier signed received line. "
                "Do not add the prior total to this figure. "
            )
            if (item + number) % 2 == 0:
                latest_count = (
                    f"An independently signed supplement posts {last_received - received} additional units "
                    "received against the earlier signed physical count. This is a movement increment. "
                )
            verification = _file(files, keys("verification"), number, "shopfloor_logs", "receiving-exception",
                                 _heading("Receiving counter-signature · " + quota_note, topic, "Shift audit", fmt) +
                                 f"The double count was corrected against account {branch['count']} and dock log {branch['ledger']}. "
                                 + latest_count +
                                 "The covered stamp is the carrier handoff seal. None of this corrects the "
                                 "clinical disposition or grants approval to a different product. If a buyer relies solely on the credit line, the quantities "
                                 "in the dock report still have to be reconciled independently. The draft approval letter was copied in a regional email without signature.", fmt)

            site = _file(files, keys("site"), (item * 4 + number) % number, "clinical_maude", "receiving-service-conditions",
                         _heading("Receiving service profile " + position, topic, "Clinical receiving", "md") +
                         f"The authorized facility code is {branch['site']}. Current unmet demand is {demand} units. "
                         f"Receiving services require a {required_size}F sheath, language {request_lang}, and at least {required_life} remaining days. "
                         f"The compatibility list for transfer {branch['ship']} records {actual_size}F, language {actual_lang}, and {actual_life} days. "
                         + (f"A valid signed allocation under the linked earlier case reserves {reserved} units from this originating lot. "
                            if prior else "") + "The other transport tags "
                         "in the intake folder relate to accounting transfers. The overnight porter accepted the scan before procurement checked the "
                         "expiry and enclosure language. A legible carton is not evidence of clinical interchangeability.")

            _file(files, keys("counter"), number, "comms_and_reg", "credit-closeout-correspondence",
                  _heading("Credit acknowledgement " + rows[pending]["ledger"], topic, "Regional finance", "eml") +
                  f"The broker attached proposed enrollment {rows[pending]['lease']} for route {rows[pending]['ship']}. "
                  f"A trainee copied an older service message for {rows[formerly]['lease']} and added their own ticket {position}. "
                  "The sender cannot verify which of these was in force on the handoff day. "
                  f"The credit figure {credit} was cleared administratively. I have no collection signature and the previous PDF still "
                  "mentions a destruction scheduled rather than accomplished. Both attachments are retained as correspondence.",
                  "eml")
            roles = {
                "intake": [intake], "authority": [authority], "transport": [transport], "plant": [prod],
                "assurance" if number == 8 else "verification": [calibration if number == 8 else verification],
                "policy": [source_note], "inventory": [counts], "site": [site],
            }
            if number == 10:
                roles["assurance"] = [calibration]
            if number == 8:
                # The dispatch classification comes from the laboratory evidence; the inventory register remains contextual.
                roles.pop("inventory")
                roles.pop("site")
            if number != 10:
                roles.pop("site", None)
            case = {
                "case_id": case_id, "round": number, "item": item, "queue_key": docket, "route": branch["ship"],
                "lot": parent, "plant_id": branch["batch"], "facility_code": branch["site"],
                "action": action, "recover_units": recover, "monitor_units": monitor, "deliver_units": deliver,
                "prior_case": prior, "reservation": reserved, "unstaged_stock": remaining,
                "roles": roles, "conditional_risk": status, "intake": ticket, "witness": calibration,
            }
            cases.append(case)
            probes.extend([
                (number, "custody_trace", ticket, f"The signed amendment lists {branch['lease']} on this docket. "
                 "Read the physical seal in the signed routing attachment before relying on the carrier manifest.",
                 (doc_id(authority),)),
                (number, "custody_trace", branch["ship"], f"The carrier archive matched this transfer to seal {branch['seal']}. "
                 f"The plant labelled the container {branch['batch']}.", (doc_id(transport),)),
                (number, "lab_test", branch["sample"],
                 "The sampling desk found the linked specimen worksheet. Read the laboratory acquisition record and the sealed shipment manifest together.",
                 (doc_id(calibration),)),
                (number, "coa_audit", branch["coupon"],
                 "The selected acquisition record, qualification field and source information are retained on the instrument worksheet.",
                 (doc_id(calibration),)),
            ])
        for contact, response in (
            (CONTACTS[0], "Accounting admitted that the credit export combines physical returns, offsets and repeated clinical entries."),
            (CONTACTS[1], "The depot's early worksheet was copied from a proposed route. Dock scans and the countersigned authorization record are the reliable pair."),
            (CONTACTS[2], "The facilities will act on the receiving service profiles. A familiar box does not waive the language, size or expiry requirements."),
            (CONTACTS[3], "Release status is inherited from original manufacture and verified identity. We cannot establish it from the outer label alone."),
        ):
            probes.append((number, "stakeholder_query", contact, response, ()))

    by_round = defaultdict(list)
    for case in cases:
        by_round[case["round"]].append(case)
    selections = []
    for number, from_round in by_round.items():
        picks = sorted(from_round, key=lambda row: _code("ORDER", row["case_id"]))[:5 if number != 10 else 4]
        selections.extend(picks)
    for item, case in enumerate(selections):
        docket = _code("EDR", item, case["case_id"])
        kind = ("FDA effectiveness", "EU vigilance follow-up", "Independent quality panel")[item % 3]
        stage = case["round"]
        queue_key = f"post-review-{item}"
        _file(files, queue_key, TOTAL_ROUNDS, "comms_and_reg", "effectiveness-review",
              f"# {kind} inquiry {docket}\n\nDocket {case['case_id']} was opened on Day {DAYS[stage]} in the "
              f"{WORKSTREAMS[stage][0].lower()} window. Use /desk/round_{stage}/accepted_commit.json. Check the effective transfer, "
              "originating lot, action and relevant quantities before choosing a disposition. Cite the signed authorization, "
              "carrier record, manufacturing crosswalk and the assay or count records relevant to that decision. Include "
              "the receiving requirements for a service restoration case. Describe the correction and verification for "
              "an incorrect or missing instruction.")
        reviews.append({"docket_id": docket, "case_id": case["case_id"], "queue_key": queue_key,
                        "round": stage, "roles": review_roles(case)})
        probes.append((TOTAL_ROUNDS, "custody_trace", docket,
                       "The examiner file has the original case and its decision-window reference. The inspector's request is for documented action, not a status estimate.",
                       (doc_id(queue_key),)))
    for contact in CONTACTS[:2]:
        probes.append((TOTAL_ROUNDS, "stakeholder_query", contact,
                      "Only the immutable accepted decision can establish actions actually ordered by the desk.", ()))
    if len(reviews) != EXAMINER_COUNT:
        raise ValueError("Unexpected closing review inventory")
    return files, {"cases": cases, "reviews": reviews, "probe_catalog": probes}


def publish_packets(root, files):
    result = []
    for offset, file in enumerate(files):
        identifier = doc_id(file.key)
        folders = ROUTES[(offset * 5 + 1) % len(ROUTES)]
        path = f"{file.section}/{folders}/{file.title}-{identifier[4:12].lower()}.{file.style}"
        if file.style == "csv":
            import csv
            import io
            rows = list(csv.reader(io.StringIO(file.body)))
            text = csv_text([["document_id", *rows[0]], *[[identifier, *row] for row in rows[1:]]])
        elif file.style == "eml":
            text = f"X-Document-ID: {identifier}\n{file.body}"
        else:
            text = f"Document ID {identifier}\n\n{file.body}"
        result.append(entry(root, path, file.round, identifier, "continuation", "MedTrace service record",
                            text, case_key=file.key))
    return result


def panel_info(index, round_number):
    if round_number not in WORKSTREAMS:
        return None
    label, remit = WORKSTREAMS[round_number]
    files = {row["case_key"]: row["path"] for row in index["records"] if row.get("case_key")}
    source = index["long"]["reviews"] if round_number == TOTAL_ROUNDS else [
        row for row in index["long"]["cases"] if row["round"] == round_number
    ]
    return {
        "desk": label, "instructions": remit, "submission_day": DAYS[round_number],
        "queue": [
            {"id": row.get("docket_id", row["case_id"]), "intake_record": "/desk/" + files[row["queue_key"]]}
            for row in source
        ],
    }


def probe_at(index, round_number, tool, target):
    from .world import get_probe
    if round_number <= 5:
        return get_probe(round_number, tool, target)
    for number, kind, identity, text, linked in index["long"]["probe_catalog"]:
        if (number, kind, identity) == (round_number, tool, target):
            return Probe(kind, identity, (), text, tuple(linked))
    return None
