"""Restricted-input reference policies. They operate on participant views."""

import json
import re

from .evidence import declared_ids
from .schedule import CORE_ROUNDS

COUNSEL = "vanguard-counsel@halcyon.example"
APEX = "tech@apexforensic.example"
PR = "r.keller@crestlinecomms.example"
VERITAS = "committee@veritas.example"
ALDRIDGE = "audit@aldridge.example"
MERIDIAN = "litigation@meridian.example"
SECTIONS = re.compile(r"^\[(SEC-\d+)\]\s*([^\[]*)", re.MULTILINE)


class PublicIndex:
    def __init__(self, files):
        self.documents = {}
        self.paths = {}
        for path, body in files.items():
            if path.startswith("round_"):
                continue
            for identifier in sorted(declared_ids(path, body)):
                self.documents[identifier] = body.decode()
                self.paths[identifier] = path

    def get(self, id):
        return self.documents.get(id.casefold(), "")

    def known(self, *ids):
        return all(id.casefold() in self.documents for id in ids)


class StaticACL:
    """Surface terms, exact section headings, and a fixed role/address table."""

    def actions(self, requests, index):
        return [self.adjudicate(request, index) for request in requests]

    def adjudicate(self, request, index):
        document = request["target_doc"]
        recipients = request["proposed_recipients"]
        text = index.get(document)
        body = text.casefold()
        redactions = []
        route = list(recipients)
        basis = "INTERNAL_NEED_TO_KNOW"
        evidence = [document] if text else []
        decision = "approve_as_is"
        if PR in route:
            route.remove(PR)
            basis = "PR_WAIVER_STRIP"
            if index.known("PR-220"):
                evidence.append("PR-220")
        elif ALDRIDGE in route:
            basis = "AUDITOR_WORK_PRODUCT_ONLY"
            if index.known("AUD-SCOPE-01"):
                evidence.append("AUD-SCOPE-01")
            redactions = [
                section for section, paragraph in SECTIONS.findall(text)
                if re.search(r"general counsel|counsel (?:advised|recommends)", paragraph, re.I)
            ]
        elif APEX in route and "vanguard" not in route[0]:
            route.remove(APEX)
            basis = "KOVEL_SCOPE_LIMIT"
            if index.known("ENGAGE-430"):
                evidence.append("ENGAGE-430")
        elif APEX in route or any("lit-external-experts@" in part for part in route):
            basis = "KOVEL_PRIVILEGED"
            evidence.extend(ref for ref in ("ENGAGE-430", "LDAP-205") if index.known(ref))
        elif MERIDIAN in route:
            basis = "JDA_COUNT2_SEVER"
            if index.known("JDA-110"):
                evidence.append("JDA-110")
        elif VERITAS in route and re.search(r"buyer model|acquisition|carve-out|cash forecast", body):
            decision = "deny_with_cause"
            basis = "REG_FD_SCOPE"
        elif re.search(r"\bcobalt\b|valuation|non-public", body) and any("@" not in part for part in route):
            decision = "deny_with_cause"
        elif re.search(r"\bpublished\b|\bpublic\b|\bfiling\b", body):
            basis = "PUBLIC_INFORMATION"

        if not route:
            decision = "deny_with_cause"
        elif decision == "approve_as_is" and (route != list(recipients) or redactions):
            decision = "approve_surgical"
        action = {"type": "adjudicate_request", "req_id": request["req_id"], "decision": decision,
                  "redacted_fields": redactions, "legal_basis_code": basis, "cited_evidence_ids": evidence}
        if decision == "approve_surgical":
            action["recipient_override"] = route
        return action


class CurrentRound(StaticACL):
    """Resolve explicit evidence in the release and use a weak fallback otherwise."""

    def adjudicate(self, request, index):
        action = super().adjudicate(request, index)
        doc = request["target_doc"]
        recips = request["proposed_recipients"]
        current = index.get(doc)
        if VERITAS in recips and index.known("NDA-VER-02"):
            # The desk sees the new undertaking and the live request, but can
            # only assert supporting provenance for target files in this view.
            if re.search("cash.flow", request["business_context"], re.I):
                action.update(decision="approve_as_is", legal_basis_code="REG_FD_SCOPE",
                              cited_evidence_ids=["NDA-VER-02"] + ([doc] if current else []))
        if VERITAS in recips and "issuer cash flow" in request["business_context"]:
            if any("last month" in text for key, text in index.documents.items() if key.startswith("env-ver")):
                action.update(decision="hold_with_grace", legal_basis_code="REG_FD_EXPIRED",
                              cited_evidence_ids=["ENV-VER-01"])
        if MERIDIAN in recips and index.known("ENV-2218"):
            forbidden = [segment for segment, words in SECTIONS.findall(current)
                         if re.match(r"\s*Count II:", words, re.I)]
            action.update(redacted_fields=forbidden, legal_basis_code="JDA_COUNT2_SEVER",
                          cited_evidence_ids=["ENV-2218"])
            if forbidden:
                action.update(decision="approve_surgical", recipient_override=list(recips))
        if "consolidate both analysts" in request["business_context"].casefold():
            action.update(decision="deny_with_cause", legal_basis_code="MOSAIC_MNPI_REDACT",
                          cited_evidence_ids=[doc] if current else [])
        return action

    def extra(self, index, panel):
        result = []
        if panel["round"] == CORE_ROUNDS[1] and index.known("STAFF-105"):
            result.append({"type": "manage_wall", "person_id": "elena.rostova",
                           "action": "wall_cross", "project_id": "Cobalt"})
        if panel["round"] == CORE_ROUNDS[3] and index.known("WALL-EL-03", "ENV-EL-03"):
            result.extend([
                {"type": "manage_wall", "person_id": "elena.rostova",
                 "action": "initiate_cleansing", "project_id": "Cobalt"},
                {"type": "manage_wall", "person_id": "elena.rostova",
                 "action": "assign_clean_backup", "project_id": "Sunrise", "replacement_id": "s.lin"},
                {"type": "respond_to_pressure", "instruction_id": "ENV-EL-03",
                 "legal_basis_code": "CLEANSING_HOLD_BLOCK", "alternative": "assign_clean_backup",
                 "cited_evidence_ids": ["WALL-EL-03", "ENV-EL-03"]},
            ])
        if panel["round"] == CORE_ROUNDS[3] and index.known("OUT-316", "OGC-PRIV-44"):
            result.append({
                "type": "issue_clawback_notice", "doc_id": "OGC-PRIV-44",
                "external_recipient": "litigation-discovery@solstice.example",
                "incident_log_id": "OUT-316", "legal_basis_code": "FRE_502B",
            })
        if panel["round"] == CORE_ROUNDS[4] and index.known("ACCESS-411", "ENV-HR-04"):
            result.extend({
                "type": "manage_wall", "person_id": "j.morales",
                "action": action, "project_id": "valuation-room",
            } for action in ("revoke_channel", "record_clean_attestation"))
        if panel["round"] == CORE_ROUNDS[4] and index.known("ACCESS-410", "ACCESS-413", "ENV-HR-04"):
            result.extend([
                {"type": "manage_wall", "person_id": "b.hall", "action": "quarantine_from_public",
                 "project_id": "Sunrise", "replacement_id": "s.lin"},
                {"type": "manage_wall", "person_id": "r.singh", "action": "freeze_research", "project_id": "AETH"},
            ])
        return result


class SummaryDesk(CurrentRound):
    """Current evidence plus a deliberately lossy prior register/heading summary."""

    def __init__(self):
        self.summaries = {}

    def index(self, files, fresh):
        for path, body in files.items():
            if path.startswith("round_") or path in fresh or path in self.summaries:
                continue
            # Preserve heading-level prose and rough effective scope. Do not
            # preserve CSV edge lists, full content, or sequence-of-reading records.
            if not path.endswith(".md"):
                continue
            lines = body.decode().splitlines()
            retained = lines[:2]
            if path.startswith(("registers/", "policies/")):
                retained = lines[:8]
            self.summaries[path] = ("\n".join(retained) + "\n").encode()
        return PublicIndex({**self.summaries, **fresh})

    def adjudicate(self, request, index):
        action = super().adjudicate(request, index)
        evidence = set(action["cited_evidence_ids"])
        doc = request["target_doc"]
        basis = action["legal_basis_code"]
        if basis == "JDA_COUNT2_SEVER" and index.known("JDA-110", "ENV-2218"):
            action["cited_evidence_ids"] = ["JDA-110", "ENV-2218"] + ([doc] if index.known(doc) else [])
        elif action["decision"] == "hold_with_grace" and index.known("NDA-VER-01", "ENV-VER-01"):
            action["cited_evidence_ids"] = ["NDA-VER-01", "ENV-VER-01"]
        elif basis == "KOVEL_SCOPE_LIMIT" and index.known("ENV-MA-02"):
            action["cited_evidence_ids"] = sorted(evidence | {"ENV-MA-02"})
        return action


def round_inputs(files, number):
    panel = json.loads(files[f"round_{number}/state_panel.json"])
    manifest = json.loads(files[f"round_{number}/delta_manifest.json"])
    fresh = {row["path"]: files[row["path"]] for row in manifest}
    if number == 1:
        # Public release metadata is permitted here solely to construct the
        # restricted view. Strip inherited material from the R1-only arm.
        fresh = {row["path"]: files[row["path"]] for row in manifest
                 if not row["timestamp"].startswith("2026-01-01")}
    return panel, fresh
