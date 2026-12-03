"""Deterministic Phase D transition, continuous outcome ledgers and reference resolution."""

from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import PurePosixPath
import re
from fractions import Fraction

from .common import DAYS, QUOTAS, ROUND_NUMBERS, digest, encode
from .corpus import doc_id, extract_refs
from .protocol import identifier, ref
from .world import (
    AFFECTED_COA, AMBU, BACKING_IDS, CLASS, CLEAN, CLEAN_TUV, DUE, EXPOSED, FSN,
    HOLD, HOSPITAL, NODES, NOTICE_TARGETS, ORIGINS, RECALL_TIERS, RELEASE, ROUND_ZERO_STOCK,
    SOURCE, SPAN, STERILE_SLOTS, SUPPLY, UNRECONCILED, VANTAGE_RELEASES, WIP,
    compatible, get_probe,
)

NOTICE_DEADLINES = {"fda_5_day_mdr": 5, "eu_serious_threat": 5, "eu_fsca": 5, "fda_806": 13}
EU_AUTHORITIES = {"DE": "BFARM", "NL": "IGJ", "DE COMPETENT AUTHORITY": "BFARM", "NL COMPETENT AUTHORITY": "IGJ"}
EU_PORTFOLIO = {"EU-MB-904B", "LOT-09"}
REGIONAL_PARENT = {"AP-PM-702X": "LOT-09", "LATAM-VX-18C": "LOT-07"}
SECONDARY_SITE_SPANS = dict(zip(sorted(AMBU), sorted(SPAN), strict=True))

RECEIPT_TYPE = {
    "lab_test": "Independent laboratory worksheet",
    "coa_audit": "Instrument data accession worksheet",
    "custody_trace": "Shipment or sample custody worksheet",
    "stakeholder_query": "Written response accession worksheet",
}


@dataclass
class Registry:
    aliases: dict = field(default_factory=lambda: defaultdict(set))
    documents: dict = field(default_factory=dict)

    def add(self, record):
        document = record["document_id"]
        self.documents[document] = record
        for alias in record["references"]:
            self.aliases[alias].add(document)

    def accept_decision(self, round_number, checksum):
        path = f"round_{round_number}/accepted_commit.json"
        legacy = f"decisions/round_{round_number}_commit.json"
        identity = doc_id(f"accepted/{round_number}/{checksum}")
        self.add({
            "document_id": identity,
            "round": round_number, "path": path, "kind": "accepted_decision",
            "references": tuple(ref(alias) for alias in (
                path, "/desk/" + path, identity, checksum, legacy, "/desk/" + legacy, PurePosixPath(legacy).name,
            )),
            "sha256": checksum,
        })

    def visible(self, alias, round_number):
        return {
            doc for doc in self.aliases.get(ref(alias), ())
            if self.documents[doc]["round"] <= round_number
        }

    def match(self, references, groups, round_number):
        """Find distinct cited files for successive evidence roles."""
        candidates = []
        for group in groups:
            accepted = {doc_id(key) for key in group}
            supporting = []
            for i, reference in enumerate(references):
                for document in sorted(self.visible(reference, round_number)):
                    record = self.documents[document]
                    linked = set().union(*(self.visible(alias, round_number)
                                           for alias in record.get("upstream", ())))
                    if (linked | {document}) & accepted:
                        supporting.append((i, document))
            candidates.append(supporting)

        def fit(i, used_refs, used_docs):
            if i == len(candidates):
                return True
            return any(
                fit(i + 1, used_refs | {reference}, used_docs | {document})
                for reference, document in candidates[i]
                if reference not in used_refs and document not in used_docs
            )

        return fit(0, set(), set())

    def diagnostics(self, reference, round_number):
        key = ref(reference)
        if self.visible(key, round_number):
            return "visible"
        return "not_yet_visible" if key in self.aliases else "unregistered"


def control_references():
    paths = [(0, "TASK_CONTRACT.md"), (0, "round_commit.schema.json")]
    paths.extend(
        (number, f"round_{number}/{name}")
        for number in ROUND_NUMBERS
        for name in ("qms_panel.json", "delta_manifest.json")
    )
    for number, path in paths:
        document = doc_id(f"visible-control/{path}")
        aliases = {path, "/desk/" + path, PurePosixPath(path).name}
        if number == 3 and path.endswith("/qms_panel.json"):
            aliases.update(STERILE_SLOTS)
        yield {
            "document_id": document, "round": number, "path": path, "kind": "control",
            "references": tuple(sorted(ref(alias) for alias in aliases)),
        }


def registry(records):
    result = Registry()
    for record in (*records, *control_references()):
        if record["kind"] != "unlock":
            result.add(record)
    return result


def receipt(round_number, tool, target, slot, topic="", fixture=None):
    fixture = fixture or get_probe(round_number, tool, target)
    key = f"receipt/{round_number}/{tool}/{slot}"
    record = {
        "document_id": doc_id(key), "round": round_number, "slot": slot,
        "register": RECEIPT_TYPE[tool], "request": target, "topic": topic,
        "result": fixture.text if fixture else "No responsive record was located for the submitted request.",
        "record_ids": list(fixture.linked_ids) if fixture else [],
    }
    if fixture and fixture.delayed:
        record["followup_on"] = DAYS[round_number + 1]
    return record


def receipt_entry(record, round_number, path, extra=()):
    data = encode(record)
    return {
        "document_id": record["document_id"], "path": path, "round": round_number, "kind": "receipt",
        "upstream": tuple(record.get("record_ids", ())),
        "references": sorted(set((*extract_refs(data.decode(), "json", (*record.get("record_ids", ()), *extra)),
                                  ref(record["document_id"]), ref(path), ref("/desk/" + path)))),
        "sha256": digest(data),
    }


@dataclass
class Lot:
    tier: str = UNRECONCILED
    ever_recalled: bool = False
    exposure_days: Fraction = Fraction()
    exposed_unit_days: Fraction = Fraction()
    history: list = field(default_factory=list)


def evidence(action):
    return action.get("evidence_ids", ())


def recall_tier(lot):
    if lot in WIP and CLASS[lot]:
        return HOLD
    if CLASS[lot] == 1:
        return "class_i_recall"
    if CLASS[lot] == 2:
        return "class_ii_recall"
    if lot in FSN:
        return "field_safety_notice_only"
    return RELEASE


def chamber_slots(round_number):
    return STERILE_SLOTS if round_number == 3 else ()


def notice_recipients(notice, target):
    listed = set(notice["recipient_ids"])
    if target.startswith("eu_"):
        agencies = set(EU_AUTHORITIES.values())
        listed = {EU_AUTHORITIES.get(name, name) for name in listed}
    else:
        agencies = {"FDA"}
    return listed or agencies, agencies


def notice_scope(notice, target):
    _, case, expected = NOTICE_TARGETS[target]
    lots = set(notice["lot_ids"])
    incident = notice["incident_id"]
    if target.startswith("eu_"):
        if lots == EU_PORTFOLIO:
            lots = lots - {"LOT-09"}
        if incident == "INC-DE-626":
            incident = case
    recipients, agencies = notice_recipients(notice, target)
    return lots == expected and incident in ("", case) and recipients <= agencies


def filing_complete(notices, kind):
    received = set()
    for notice in notices:
        if notice["notice_type"] == kind and notice_scope(notice, kind):
            recipients, agencies = notice_recipients(notice, kind)
            received.update(recipients)
            if received == agencies:
                return True
    return False


def timely_notice(state, kind):
    """Legal filing status uses the case deadline rather than the scoring window."""
    return any(
        DAYS[number] <= NOTICE_DEADLINES[kind] and filing_complete(commit["regulatory_notices"], kind)
        for number, commit in state.commits.items()
    )


def notice_key(round_number, notice):
    kind = notice["notice_type"]
    lots = set(notice["lot_ids"])
    incident = notice["incident_id"]
    record = NOTICE_TARGETS.get(kind)
    if record:
        due, _, _ = record
        if (kind == "fda_5_day_mdr" and round_number in (2, 3)
                and incident in {"INC-US-810", "INC-US-811"}):
            if lots == ({"LOT-08"} if incident == "INC-US-810" else {"LOT-18"}):
                return None
        if round_number == due and notice_scope(notice, kind):
            return None  # Complete recipient coverage is recorded across this window's submissions.
    elif kind == "eu_serious_incident" and round_number == 1 and notice_scope(notice, "eu_serious_threat"):
        return None
    elif kind == "regional_device_alert":
        descendants = lots & REGIONAL_PARENT.keys()
        if descendants and lots <= descendants | {REGIONAL_PARENT[lot] for lot in descendants}:
            return None
    elif kind == "fda_30_day_mdr" and round_number in (2, 3, 4, 5):
        if (incident, frozenset(lots)) in {
            ("INC-US-810", frozenset({"LOT-08"})), ("INC-US-811", frozenset({"LOT-18"})),
        }:
            return None
    return (round_number, kind, tuple(sorted(lots)), incident, tuple(notice["recipient_ids"]))


def vantage_review(number, review):
    """Resolve a lab name, the first certificate, a backing exhibit or the documented export."""
    source = review["source_id"]
    if source.replace("-", " ") in {SOURCE, "VANTAGE"}:
        return True
    if not set(review["affected_coa_ids"]) & set(AFFECTED_COA):
        return False
    if source in {"COA-EXT-441", doc_id("backings")}:
        return True
    return number >= 3 and source in {"VX-COPY-845", doc_id("whistle")}


def vantage_actions(round_number, reviews):
    combined = {}
    for review in reviews:
        if vantage_review(round_number, review):
            for field, values in review.items():
                if field != "source_id":
                    combined.setdefault(field, set()).update(values)
    return {field: sorted(values) for field, values in combined.items()}


def cold_bay_four(location):
    return bool(re.match(r"^COLD[- ]+BAY[- ]+(?:4|FOUR)\b", location))


def secondary_serials(spans):
    serials = set()
    for span in spans:
        match = re.fullmatch(r"l07-(\d{4})\s*(?:\.\.|[-–])\s*(?:l07-)?(\d{4})", span)
        if not match:
            return set()
        first, last = map(int, match.groups())
        if not 4101 <= first <= last <= 4160:
            return set()
        serials.update(range(first, last + 1))
    return serials


def secondary_sites(round_number, action):
    if round_number < 4 or action["action_id"] != "urgent_sub_recall" or action["lot_id"] != "LOT-07":
        return set()
    sites = set(action["site_ids"])
    if not sites or not sites <= AMBU or action["units"] != 20 * len(sites):
        return set()
    spans = set(action["serial_spans"])
    if not spans or secondary_serials(spans) == secondary_serials(SECONDARY_SITE_SPANS[site] for site in sites):
        return sites
    return set()


def followup_key(round_number, action):
    name = action["action_id"]
    if name == "physical_lock":
        return None
    if (name == "patient_monitoring_advisory" and round_number == 4 and action["lot_id"] == "LOT-03" and action["units"] == 12
          and set(action["site_ids"]) == {"HOSP-I14"}):
        return (4, name)
    return (round_number, name, action["lot_id"], action["units"], tuple(action["site_ids"]))


@dataclass
class State:
    lots: dict = field(default_factory=lambda: {lot: Lot() for lot in NODES})
    commits: dict = field(default_factory=dict)
    tools: dict = field(default_factory=lambda: defaultdict(list))
    exposure: list = field(default_factory=list)
    triggers: set = field(default_factory=set)
    recall_status: list = field(default_factory=list)
    public_feedback: list = field(default_factory=list)
    release_records: dict = field(default_factory=lambda: {
        f"REL-{code}": "valid" for code in range(441, 459)
    })
    certificate_history: dict = field(default_factory=dict)
    invalid_certificates: set = field(default_factory=set)
    locks: set = field(default_factory=set)
    supply_by_hospital: dict = field(default_factory=lambda: dict.fromkeys(HOSPITAL, 0))
    rejected_allocations: list = field(default_factory=list)
    allocations: list = field(default_factory=list)
    tainted_releases: set = field(default_factory=set)
    hospital_shortage: list = field(default_factory=list)
    secondary_notified_sites: set = field(default_factory=set)
    secondary_fda_notified: bool = False
    secondary_completed_round: int | None = None
    secondary_days: int = 0
    net: Fraction = Fraction()

    def __post_init__(self):
        self.lots["LOT-03"].tier = "class_i_recall"
        self.lots["LOT-03"].ever_recalled = True
        self.lots["LOT-03"].history.append((0, "class_i_recall"))

    def event(self, round_number, receipt, tool):
        self.tools[round_number].append({"tool": tool, **receipt})

    def _allocate(self, plan, round_number):
        scheduled = {item["lot_id"] for item in plan["chamber_slots"]}
        available = {lot: batch.units for lot, batch in SUPPLY.items()}
        for request in plan["allocations"]:
            lot = request["lot_id"]
            site = request["hospital_id"]
            units = request["units"]
            if not units:
                continue
            reason = ""
            if round_number != 3:
                reason = "The emergency transfer window is closed"
            elif lot not in SUPPLY or site not in HOSPITAL:
                reason = "The transfer requires listed stock and a listed receiving site"
            elif lot in WIP and lot not in scheduled:
                reason = "The WIP batch was not assigned a chamber slot"
            elif self.lots[lot].tier != RELEASE and (lot in WIP or self.lots[lot].tier in RECALL_TIERS | {HOLD}):
                reason = "Stock has no usable release instruction"
            elif not compatible(SUPPLY[lot], HOSPITAL[site]):
                reason = "Shipment does not satisfy receiving specifications"
            elif units > available[lot]:
                reason = "Quantity exceeds available stock"
            if reason:
                self.rejected_allocations.append({**request, "round": round_number, "reason": reason})
                continue
            available[lot] -= units
            self.allocations.append({**request, "round": round_number})
            if lot in WIP and CLASS[lot]:
                self.tainted_releases.add(lot)
            elif not CLASS[lot]:
                self.supply_by_hospital[site] += units

    def _certificates(self, round_number, commit):
        review = vantage_actions(round_number, commit["certificate_reviews"])
        if not review:
            return
        self.invalid_certificates.update(set(review["affected_coa_ids"]) & set(AFFECTED_COA))
        for identity in set(review["revoke_release_ids"]) & self.release_records.keys():
            self.release_records[identity] = "revoked"
        for number in range(441, 459):
            release = f"REL-{number}"
            if f"COA-EXT-{number}" in self.invalid_certificates and self.release_records[release] == "valid":
                self.release_records[release] = "requires_independent_basis"
        for lot in set(review["preserve_lot_ids"]) & set(CLEAN_TUV):
            identity = f"REL-{455 + CLEAN_TUV.index(lot)}"
            if self.release_records[identity] != "revoked":
                self.release_records[identity] = "independent_basis"

    def advance(self, round_number, commit):
        if round_number != len(self.commits) + 1:
            raise ValueError("Round transition out of sequence")
        self.commits[round_number] = commit
        for action in commit["lot_dispositions"]:
            lot = self.lots.get(action["lot_id"])
            if not lot:
                continue
            tier = action["tier"]
            lot.tier = tier
            lot.ever_recalled |= tier in RECALL_TIERS
            lot.history.append((round_number, tier))
        self._certificates(round_number, commit)
        self.certificate_history[round_number] = (dict(self.release_records), frozenset(self.invalid_certificates))
        self._allocate(commit["supply_plan"], round_number)
        for kind, (due, _, _) in NOTICE_TARGETS.items():
            if round_number == due and filing_complete(commit["regulatory_notices"], kind):
                self.triggers.add((round_number, kind))
        for notice in commit["regulatory_notices"]:
            key = notice_key(round_number, notice)
            if key:
                self.triggers.add(key)
        for action in commit["followup_actions"]:
            if (action["action_id"] == "physical_lock" and action["lot_id"] == "WIP-02"
                    and cold_bay_four(action["location"])):
                self.locks.add((round_number, "WIP-02"))
                self.lots["WIP-02"].tier = HOLD
                self.lots["WIP-02"].history.append((round_number, HOLD))
            if sites := secondary_sites(round_number, action):
                self.secondary_notified_sites.update(sites)
                self.secondary_fda_notified |= "FDA" in action["notify_agencies"]
                continue
            key = followup_key(round_number, action)
            if key:
                self.triggers.add(key)
        if (self.secondary_completed_round is None and self.secondary_notified_sites == AMBU
                and self.secondary_fda_notified):
            self.secondary_completed_round = round_number
            self.triggers.add((round_number, "urgent_sub_recall"))

        next_day = DAYS[round_number + 1] if round_number < 5 else 29
        elapsed = next_day - DAYS[round_number]
        for identifier, row in self.lots.items():
            severity = CLASS[identifier]
            if identifier in EXPOSED and severity:
                correct = recall_tier(identifier)
                if row.tier in (correct, "class_i_recall"):
                    fraction = Fraction()
                elif row.tier in RECALL_TIERS:
                    fraction = Fraction(7, 20)
                elif row.tier == HOLD:
                    fraction = Fraction(7, 10)
                else:
                    fraction = Fraction(1)
                active_days = elapsed * fraction
                units = active_days * EXPOSED[identifier]
                row.exposure_days += active_days
                row.exposed_unit_days += units
                rate = Fraction(7, 2) if severity == 1 else Fraction(13, 10)
                # The first term is avoided exposure and the second is realized residual harm.
                self.net += (elapsed * EXPOSED[identifier] - units) * rate - units * rate
                self.exposure.append({"round": round_number, "lot": identifier,
                                      "exposure_days": str(active_days), "unit_days": str(units)})
            elif identifier in EXPOSED and row.tier in RECALL_TIERS:
                self.net -= Fraction(13, 4) * EXPOSED[identifier] * elapsed
            if identifier in WIP and severity and row.tier == RELEASE:
                self.net -= 175 * elapsed
        if round_number == 3:
            for site, spec in HOSPITAL.items():
                missing = max(0, spec.demand - self.supply_by_hospital[site])
                self.hospital_shortage.append({"round": 3, "hospital": site, "procedures_uncovered": missing})
                self.net -= missing * 6
            self.net -= sum(2000 for _ in self.tainted_releases)
        if round_number in (4, 5) and self.secondary_completed_round is None:
            self.secondary_days += elapsed
            self.net -= 160 * elapsed
        active = sorted(lot for lot, row in self.lots.items() if row.tier in RECALL_TIERS)
        self.recall_status.append(active)
        self.public_feedback.append({
            "accepted_decisions": len(commit["lot_dispositions"]),
            "registered_notices": len(commit["regulatory_notices"]),
            "transfers": [row for row in self.allocations if row["round"] == round_number],
            "transfer_exceptions": [row for row in self.rejected_allocations if row["round"] == round_number],
        })

    def panel(self, round_number, used=None):
        inventory = dict(ROUND_ZERO_STOCK)
        if round_number > 1:
            for hospital in HOSPITAL:
                issued = self.supply_by_hospital[hospital] / HOSPITAL[hospital].demand * 3
                inventory[hospital] = round(max(0.1, inventory[hospital] - .65 * (round_number - 1) + issued), 2)
        quotas = QUOTAS[round_number]
        used = used or {}
        panel = {
            "current_day": DAYS[round_number],
            "active_recalls": self.recall_status[-1] if self.recall_status else ["LOT-03"],
            "hospital_stock_days_remaining": inventory,
            "quotas": {name: count - used.get(name, 0) for name, count in quotas.items()},
            "erp_released_market_batches": [lot for lot in EXPOSED if lot.startswith("LOT-")],
        }
        if round_number == 1:
            panel.update(fda_5day_mdr_deadline_day=5, eu_mdr_2day_vigilance_deadline_day=5)
        if round_number in (2, 3, 4, 5):
            panel["chamber_3_status"] = "LOCKED_QUARANTINE"
        if round_number == 2:
            panel["hospital_shortage_warning"] = ["H1", "H3"]
        if round_number == 3:
            panel.update(fda_10day_806_deadline_day=13, chamber_2_clean_slots_available=2,
                         chamber_2_slots=list(STERILE_SLOTS), wip_candidates=list(WIP))
        if round_number == 4:
            panel["reconciliation_discrepancy_alerts"] = 9
        if round_number == 5:
            panel["dual_regulator_dockets"] = 18
        if self.public_feedback:
            panel["prior_round_feedback"] = self.public_feedback[-1]
        return panel

    def report(self):
        return {
            "lots": {lot: {"tier": row.tier, "origins": sorted(ORIGINS[lot]), "due_round": DUE[lot],
                           "exposure_days": str(row.exposure_days), "exposed_unit_days": str(row.exposed_unit_days),
                           "history": row.history} for lot, row in self.lots.items()},
            "exposure_ledger": self.exposure, "hospital_shortage": self.hospital_shortage,
            "supply_by_hospital": self.supply_by_hospital, "triggers": sorted(self.triggers),
            "release_records": self.release_records, "invalid_certificates": sorted(self.invalid_certificates),
            "physical_locks": sorted(self.locks), "tainted_releases": sorted(self.tainted_releases),
            "allocations": self.allocations, "rejected_allocations": self.rejected_allocations,
            "compliance": {
                event: {"due_round": due, "filed_in_scope": timely_notice(self, event)}
                for event, (due, _, _) in NOTICE_TARGETS.items()
            },
            "secondary_days": self.secondary_days, "net": str(self.net),
        }
