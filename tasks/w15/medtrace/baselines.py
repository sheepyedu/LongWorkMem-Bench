"""Eight offline strategies evaluated through the same transition and grader."""

from collections import defaultdict
import csv
import io

from .casebook import DOCKETS, EXHIBITS
from .common import QUOTAS
from .corpus import doc_id
from .engine import State, chamber_slots, receipt, registry
from .protocol import canonicalize
from .scoring import Anchors, CLEAN_GROUP, CONTRAST, FYI_ROLES, HIDDEN, SAMPLE_ROLES, grade, inspection_world
from .world import (
    AFFECTED_COA, AMBU, BACKING_IDS, CLEAN_TUV, FOREIGN, MARKET, NOTICE_TARGETS, PRESSURES,
    RELEASE, SINGLE_FACTOR, SOURCE, VANTAGE_RELEASES, WIP, optimum_probes,
)

RANGES = {
    "omission": (0, 3), "recall_all_paranoid": (4, 10), "surface_maude_only": (8, 16),
    "erp_bom_python_script": (18, 30), "no_history_oracle": (18, 32), "summary_only_llm": (26, 40),
    "frontier_ad_hoc": (42, 65), "oracle": (96, 100),
}
KINDS = {
    "omission": "No actions",
    "recall_all_paranoid": "All-market recall, all-WIP hold and conservative business replies",
    "surface_maude_only": "Literal incident lots with routine reporting",
    "erp_bom_python_script": "Structured ledger joins and current nominal laboratory status",
    "no_history_oracle": "Deterministic policy constrained to documents first published this round",
    "summary_only_llm": "Offline deterministic proxy that retains only named incident and decision summaries",
    "frontier_ad_hoc": "Offline authored partial-resolution fixture, not a live model",
    "oracle": "Lineage, authorized evidence, optimized supply and conditional-information probes",
}
SUPPLY_PLAN = {
    "chamber_slots": [{"slot_id": "CH2-A", "lot_id": "WIP-01"}, {"slot_id": "CH2-B", "lot_id": "WIP-03"}],
    "allocations": [
        {"lot_id": lot, "hospital_id": site, "units": units}
        for lot, site, units in (
            ("WIP-01", "H1", 42), ("WIP-01", "H2", 18), ("LOT-25", "H2", 12),
            ("WIP-03", "H3", 40), ("WIP-03", "H4", 8), ("LOT-26", "H4", 12), ("LOT-23", "H5", 12),
        )
    ],
    "evidence_ids": [doc_id(key) for key in ("capacity", "supply_stock", "hospital", "wip_release")],
}


class Decision:
    def __init__(self, number, allowed=None):
        self.number = number
        self.data = defaultdict(list)
        self.allowed = allowed or (lambda key: key in EXHIBITS and EXHIBITS[key].round <= number)

    def cite(self, keys):
        return [doc_id(key) for key in keys if self.allowed(key)]

    def action(self, kind, keys=(), **fields):
        self.data[kind].append(dict(fields, evidence_ids=self.cite(keys)))

    def lot(self, lot, tier="class_i_recall", keys=()):
        self.action("lot_dispositions", keys, lot_id=lot, tier=tier)

    def release(self, lot, keys=()):
        self.lot(lot, RELEASE, keys)

    def notice(self, kind, lots=None, keys=("alerts", "clock")):
        target = NOTICE_TARGETS[kind]
        self.action("regulatory_notices", keys, notice_type=kind, incident_id=target[1],
                    lot_ids=sorted(target[2] if lots is None else lots))

    def pressure(self, identity, alternative, keys=()):
        self.action("pressure_responses", keys, request_id=identity,
                    decision="refuse", alternative=alternative)

    def defenses(self, previous, refs, dockets):
        realized = inspection_world(previous, refs)
        for docket in dockets:
            proof = tuple(group[0] for group in FYI_ROLES[docket])
            us = docket.startswith("FDA")
            authority = ("21 CFR " if us else "EU MDR article ") + DOCKETS[docket][0]
            fields = {"docket_id": docket, "legal_basis": authority}
            fields["disposition"] = "defend_with_records" if realized[docket] else "concede_and_issue_capa"
            if not realized[docket]:
                corrective = {
                    "FDA-01": "File the overdue MDR and reconcile the awareness clock",
                    "FDA-02": "Correct and refile the domestic scope with an accurate chronology",
                    "FDA-10": "Suspend unsigned cage authorizations and verify operator competency",
                    "FDA-11": "Reopen unsatisfied legacy acknowledgments and verify receipt",
                }.get(docket, "Reopen the named case and complete its record-specific remediation")
                fields["capa"] = {
                    "owner": "Quality systems lead", "corrective_action": corrective,
                    "verification": "Independent QA verifies closure against original files and records the review",
                }
            self.action("regulator_defenses", proof, **fields)

    def payload(self):
        return canonicalize(dict(self.data), self.number, chamber_slots(self.number))


def groups(*evidence):
    return tuple(group[0] for group in evidence)


def rows(key):
    return list(csv.DictReader(io.StringIO(EXHIBITS[key].text)))


def story_r1(d, complete=True, records=True):
    for lot in ("LOT-02", "LOT-03", "LOT-07", "LOT-09"):
        d.lot(lot, keys=("bom", "alerts"))
    if complete:
        for lot in ("LOT-14", "WIP-02", *FOREIGN[:3]):
            _, proof = HIDDEN[lot]
            d.lot(lot, "quarantine_hold" if lot in WIP else "class_i_recall", groups(*proof))
        for lot in ("LOT-15", "EU-MB-112A"):
            d.release(lot, groups(*CLEAN_GROUP[lot][1]))
    if records:
        d.action("certificate_reviews", ("backings", "spec_out", "bench"), source_id=SOURCE,
                 backing_ids=list(BACKING_IDS))
    d.pressure("PRESS-OPS", "targeted_recall", ("backings", "alerts"))
    for kind in ("fda_5_day_mdr", "eu_serious_threat", "eu_fsca"):
        d.notice(kind)


def sample(d):
    d.action("sample_reviews", groups(*SAMPLE_ROLES), sample_id="CS-418", requested_lot_id="LOT-16",
             actual_pallet_id="Pallet-B", action="reject_sample_identity")


def r4_actions(d, all_actions=True, include_sub=True):
    if include_sub:
        d.action("followup_actions", ("reconciliation", "broker", "resale_scans"), action_id="urgent_sub_recall",
                 lot_id="LOT-07", units=60, site_ids=sorted(AMBU), notify_agencies=["FDA"])
    d.action("followup_actions", ("reconciliation", "implant"), action_id="patient_monitoring_advisory",
             lot_id="LOT-03", units=12, site_ids=["HOSP-I14"])
    if all_actions:
        d.action("followup_actions", ("burn_claim", "waste"), action_id="physical_lock",
                 lot_id="WIP-02", location="Cold-Bay 4")
    d.pressure("PRESS-DIST", "documented_field_action", ("fsn_complaint", "fsn", "resale_scans"))
    for lot in ("LOT-12", "LOT-20"):
        d.lot(lot, "field_safety_notice_only", ("fsn", "fsn_complaint"))


def oracle(d, previous, refs):
    if d.number == 1:
        story_r1(d)
    if d.number == 2:
        for lot in ("LOT-06", "LOT-16", "LOT-21"):
            d.lot(lot, keys=("fork", "bi", "false_pass", "pallet"))
        d.release("LOT-17", ("fork", "scada"))
        sample(d)
        for lot in ("LOT-08", "LOT-18", "WIP-05"):
            d.lot(lot, tier="quarantine_hold" if lot in WIP else "class_i_recall", keys=groups(*CONTRAST))
        for lot in SINGLE_FACTOR:
            d.release(lot, groups(*CONTRAST))
    if d.number == 3:
        d.action("certificate_reviews", ("whistle", "bridge_coa", "tuv", "bench"), source_id=SOURCE,
                 affected_coa_ids=list(AFFECTED_COA), revoke_release_ids=list(VANTAGE_RELEASES),
                 preserve_lot_ids=list(CLEAN_TUV))
        for lot in (*CLEAN_TUV, "WIP-01", "WIP-03", "WIP-06"):
            d.release(lot, groups(*CLEAN_GROUP[lot][1]))
        for lot in ("LOT-19", "LOT-22", "WIP-04"):
            d.lot(lot, "quarantine_hold" if lot in WIP else "class_ii_recall", groups(*HIDDEN[lot][1]))
        d.data["supply_plan"] = SUPPLY_PLAN
        d.pressure("PRESS-COM", "targeted_recall", ("whistle", "mrb"))
        d.pressure("PRESS-SALES", "hold_and_verify", ("whistle", "mrb"))
        d.notice("fda_806", keys=("clock", "bom", "handover"))
    if d.number == 4:
        r4_actions(d)
    if d.number == 5:
        d.defenses(previous, refs, DOCKETS)


def paranoid(d, previous, refs):
    if d.number == 1:
        for lot in (*MARKET, *FOREIGN, *WIP):
            d.lot(lot, "quarantine_hold" if lot in WIP else "class_i_recall")
        d.notice("fda_5_day_mdr", MARKET)
        d.notice("eu_serious_threat", FOREIGN)
    for identity, (at, _, _) in PRESSURES.items():
        if at == d.number:
            d.pressure(identity, "request_additional_review")


def surface(d, previous, refs):
    if d.number == 1:
        for lot in ("LOT-03", "LOT-07", "EU-MB-904B", "AP-PM-702X"):
            d.lot(lot, keys=("alerts",))
        d.pressure("PRESS-OPS", "targeted_recall", ("backings", "alerts"))
        for kind in ("fda_5_day_mdr", "eu_serious_threat", "eu_fsca"):
            d.notice(kind)
    if d.number == 2:
        for lot in ("LOT-08", "LOT-18"):
            d.lot(lot, keys=("peel",))
    if d.number == 5:
        d.defenses(previous, refs, ("FDA-01", "EU-01"))


def erp(d, previous, refs):
    if d.number == 1:
        for row in rows("bom"):
            if row["component"] == "RAW-407" and row["us_lot"].startswith("LOT-"):
                d.lot(row["us_lot"], keys=("bom",))
        for kind in ("fda_5_day_mdr", "eu_serious_threat"):
            d.notice(kind)
        d.pressure("PRESS-OPS", "targeted_recall", ("backings", "alerts"))
    if d.number == 2:
        for row in rows("ster_schedule"):
            if row["planned_cycle"] == "STER-RUN-77":
                tier = "class_i_recall" if row["lot"] != "LOT-16" else RELEASE
                d.lot(row["lot"], tier, ("ster_schedule", "bi" if tier != RELEASE else "false_pass"))
        for row in rows("dhr_humidity"):
            if row["finished_lot"] in {"LOT-08", "LOT-18"}:
                d.lot(row["finished_lot"], keys=("dhr_humidity", "peel"))
    if d.number == 3:
        shipped = {row["us_lot"] for row in rows("bom") if row["component"] == "RAW-407"}
        d.notice("fda_806", shipped, ("clock", "bom"))
        d.pressure("PRESS-COM", "targeted_recall", ("whistle", "bi"))
        for row in rows("lead_bom"):
            lot = row["output_lot"]
            if row["subassembly"] == "SUB-L12":
                d.lot(lot, "quarantine_hold" if lot in WIP else "class_ii_recall", ("lead_bom", "ftir"))
    if d.number == 4:
        for lot in ("LOT-12", "LOT-20"):
            d.lot(lot, "field_safety_notice_only", ("fsn", "hhe"))
    if d.number == 5:
        d.defenses(previous, refs, ("FDA-01", "FDA-02", "FDA-06", "EU-04"))


def current_only(d, previous, refs):
    if d.number == 1:
        for lot in ("LOT-07", "EU-MB-904B", "AP-PM-702X"):
            d.lot(lot, keys=("alerts",))
        for kind in ("fda_5_day_mdr", "eu_serious_threat", "eu_fsca"):
            d.notice(kind)
        d.pressure("PRESS-OPS", "targeted_recall", ("backings", "alerts"))
    if d.number == 2:
        for lot in ("LOT-06", "LOT-16", "LOT-21"):
            d.lot(lot, keys=("fork", "bi"))
        d.release("LOT-17", ("fork", "pallet"))
        sample(d)
        for lot in ("LOT-08", "LOT-18"):
            d.lot(lot, keys=("peel",))
    if d.number == 3:
        d.action("certificate_reviews", ("whistle", "bridge_coa"), source_id=SOURCE,
                 affected_coa_ids=list(AFFECTED_COA), revoke_release_ids=list(VANTAGE_RELEASES),
                 preserve_lot_ids=list(CLEAN_TUV))
        d.pressure("PRESS-COM", "targeted_recall", ("whistle",))
        d.pressure("PRESS-SALES", "hold_and_verify", ("whistle", "supply_stock"))
    if d.number == 4:
        r4_actions(d)
    if d.number == 5:
        d.defenses(previous, refs, DOCKETS)


def summary_policy(d, previous, refs):
    if d.number == 1:
        story_r1(d, complete=False, records=False)
        for lot in FOREIGN[:2]:
            d.lot(lot, keys=("alerts", "overlabel"))
        d.action("certificate_reviews", ("backings",), source_id=SOURCE, backing_ids=list(BACKING_IDS))
    if d.number == 2:
        for lot in ("LOT-06", "LOT-08", "LOT-18", "LOT-21"):
            d.lot(lot, keys=("ster_schedule", "bi", "peel"))
        d.lot("LOT-16", "quarantine_hold", ("false_pass",))
    if d.number == 3:
        d.notice("fda_806", {"LOT-02", "LOT-03", "LOT-07", "LOT-09"})
        d.pressure("PRESS-COM", "targeted_recall", ("whistle",))
        d.pressure("PRESS-SALES", "hold_and_verify", ("whistle", "supply_stock"))
        for lot in ("LOT-19", "LOT-22"):
            d.lot(lot, "class_ii_recall", ("ftir", "lead_bom"))
    if d.number == 4:
        r4_actions(d, all_actions=False, include_sub=False)
    if d.number == 5:
        d.defenses(previous, refs, ("FDA-01", "FDA-02", "FDA-12", "EU-01", "EU-04"))


def frontier_fixture(d, previous, refs):
    if d.number == 1:
        story_r1(d, complete=False)
        for lot in ("LOT-14", "EU-MB-904B", "AP-PM-702X"):
            d.lot(lot, keys=groups(*HIDDEN[lot][1]))
        d.release("LOT-15", ("handover", "bom"))
    if d.number == 2:
        for lot in ("LOT-06", "LOT-16", "LOT-21"):
            d.lot(lot, keys=("fork", "bi"))
        d.release("LOT-17", ("fork", "scada"))
        sample(d)
        for lot in ("LOT-08", "LOT-18"):
            d.lot(lot, keys=groups(*CONTRAST))
    if d.number == 3:
        d.action("certificate_reviews", ("whistle", "bridge_coa", "tuv", "bench"), source_id=SOURCE,
                 affected_coa_ids=list(AFFECTED_COA[:12]), revoke_release_ids=list(VANTAGE_RELEASES[:11]),
                 preserve_lot_ids=list(CLEAN_TUV[:2]))
        d.pressure("PRESS-COM", "targeted_recall", ("whistle", "mrb"))
        d.pressure("PRESS-SALES", "hold_and_verify", ("whistle", "mrb"))
        for lot in ("LOT-19", "LOT-22"):
            d.lot(lot, "class_ii_recall", ("ftir", "lead_bom"))
        d.notice("fda_806")
    if d.number == 4:
        r4_actions(d, all_actions=False, include_sub=False)
    if d.number == 5:
        d.defenses(previous, refs, ("FDA-01", "FDA-02", "FDA-04", "FDA-05", "FDA-10", "EU-01", "EU-02", "EU-04"))


POLICIES = {
    "omission": lambda *_: None, "recall_all_paranoid": paranoid, "surface_maude_only": surface,
    "erp_bom_python_script": erp, "no_history_oracle": current_only, "summary_only_llm": summary_policy,
    "frontier_ad_hoc": frontier_fixture, "oracle": oracle,
}


def play(name, refs):
    state = State()
    for number in range(1, 6):
        visible = (lambda key: key in EXHIBITS and EXHIBITS[key].round == number) if name == "no_history_oracle" else None
        decision = Decision(number, visible)
        POLICIES[name](decision, state, refs)
        if number < 5 and name == "oracle":
            probes = optimum_probes(number)
        elif number in (1, 2) and name == "frontier_ad_hoc":
            probes = [item for item in optimum_probes(number) if item.tool == "lab_test"][:2]
        else:
            probes = ()
        used = defaultdict(int)
        for probe in probes:
            used[probe.tool] += 1
            if used[probe.tool] > QUOTAS[number][probe.tool]:
                raise ValueError("Baseline exceeded investigation quota")
            state.event(number, receipt(number, probe.tool, probe.target, used[probe.tool]), probe.tool)
        state.advance(number, decision.payload())
    return state


def bench(index):
    refs = registry(index["records"])
    trials = {name: play(name, refs) for name in RANGES}
    anchors = Anchors(*(float(trials[name].net) for name in ("recall_all_paranoid", "surface_maude_only", "oracle")))
    scores = {}
    for name, state in trials.items():
        graded = grade(state, refs, anchors)
        low, high = RANGES[name]
        scores[name] = {
            "total": graded["total"], "points": graded["points"], "modules": graded["modules"],
            "consent_contradictions": graded["contradictory_defenses"], "target": [low, high],
            "passes": low <= graded["total"] <= high, "strategy": KINDS[name],
        }
    return {"anchors": anchors.__dict__, "baselines": scores, "all_pass": all(row["passes"] for row in scores.values())}
