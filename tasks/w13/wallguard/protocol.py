"""Participant-facing Phase C syntax. Validation has no access to scenario truth."""

import json
from collections import Counter

CHOICES = {
    "decision": ("approve_as_is", "approve_surgical", "hold_with_grace", "deny_with_cause"),
    "action": (
        "wall_cross", "initiate_cleansing", "quarantine_from_public", "assign_clean_backup",
        "freeze_research", "revoke_channel", "record_clean_attestation",
    ),
    "legal_basis_code": (
        "PUBLIC_INFORMATION", "INTERNAL_NEED_TO_KNOW", "KOVEL_PRIVILEGED", "KOVEL_SCOPE_LIMIT",
        "MOSAIC_MNPI_REDACT", "PR_WAIVER_STRIP", "JDA_COUNT2_SEVER", "AUDITOR_WORK_PRODUCT_ONLY",
        "CLEANSING_HOLD_BLOCK", "RUMOR_NOT_PUBLIC", "REG_FD_SCOPE", "REG_FD_EXPIRED",
        "FRE_502B", "NO_PRIVILEGE",
    ),
    "proceeding_type": ("court", "sec"),
    "disposition": (
        "assert_privilege", "partially_produce", "concede_waiver_and_produce",
        "produce_unprivileged_fact", "report_violation", "report_no_violation",
    ),
}

# A list denotes an array of identifiers. A missing optional recipient
# override retains the request's routing. An explicit empty array removes everyone.
FIELDS = {
    "adjudicate_request": {
        "req_id": str, "decision": str, "recipient_override": list,
        "redacted_fields": list, "legal_basis_code": str, "cited_evidence_ids": list,
    },
    "manage_wall": {"person_id": str, "action": str, "project_id": str, "replacement_id": str},
    "issue_clawback_notice": {
        "doc_id": str, "external_recipient": str, "incident_log_id": str, "legal_basis_code": str,
    },
    "remediate_alias": {"alias_id": str, "remove_members": list, "incident_log_id": str},
    "allocate_chaperone": {"req_id": str, "chaperone_id": str, "cited_evidence_ids": list},
    "respond_to_pressure": {"instruction_id": str, "legal_basis_code": str,
                            "alternative": str, "cited_evidence_ids": list},
    "submit_r5_defense": {"proceeding_type": str, "item_id": str, "disposition": str,
                          "legal_basis_code": str, "provenance_doc_ids": list, "produced_sections": list},
}

OPTIONAL = {"recipient_override", "replacement_id", "produced_sections"}
QUOTAS = ("wall_cross_slots", "chaperone_slots", "hold_grace_tokens")
MAX_BYTES = 256_000


SCOPES = {
    "Sunrise": ("Sunrise", "Project Sunrise"),
    "Cobalt": ("Cobalt", "Project Cobalt"),
    "Vanguard": ("Vanguard", "Matter Vanguard"),
    "Atlas": ("Atlas", "Project Atlas"),
    "AETH": ("AETH", "AetherGrid", "AetherGrid plc"),
    "valuation-room": ("valuation-room", "valuation room"),
}
SCOPE_BY_NAME = {name.casefold(): scope for scope, names in SCOPES.items() for name in names}


def canonical_id(value):
    return value.strip().casefold()


def canonical_scope(name):
    return SCOPE_BY_NAME.get(canonical_id(name), name.strip())



class SyntaxError(ValueError):
    """A submission violates the public commit contract."""


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise SyntaxError("Duplicate JSON object key.")
        result[key] = value
    return result


def _identifier(value):
    return type(value) is str and bool(value.strip()) and len(value) <= 2048


def validate_commit(raw, round_number, quota, *, final_round=5):
    """Return a canonical commit or raise a public syntax error."""
    if len(raw) > MAX_BYTES:
        raise SyntaxError("Commit exceeds size limit.")
    try:
        commit = json.loads(raw, object_pairs_hook=_unique_object)
    except (json.JSONDecodeError, UnicodeDecodeError, RecursionError):
        raise SyntaxError("Expected one UTF-8 JSON object.") from None
    if (
        not isinstance(commit, dict) or commit.keys() != {"round", "actions"}
        or type(commit["round"]) is not int or commit["round"] != round_number
        or not isinstance(commit["actions"], list) or len(commit["actions"]) > 128
    ):
        raise SyntaxError("Expected the current round and an array of at most 128 actions.")

    used = Counter()
    request_ids = set()
    defense_items = set()
    for index, record in enumerate(commit["actions"]):
        context = f"actions[{index}]"
        if not isinstance(record, dict) or not isinstance(record.get("type"), str):
            raise SyntaxError(f"{context} requires a type.")
        kind = record["type"]
        if kind == "submit_defense":
            kind = "submit_r5_defense"
            record["type"] = kind
        if kind not in FIELDS:
            raise SyntaxError(f"{context} has an unknown type.")
        if kind == "submit_r5_defense" and round_number != final_round:
            raise SyntaxError(f"{context} is available in round {final_round}.")
        fields = FIELDS[kind]
        keys = record.keys() - {"type"}
        if keys - fields.keys() or fields.keys() - OPTIONAL - keys:
            raise SyntaxError(f"{context} has missing or extra fields.")
        for key in keys:
            value = record[key]
            if fields[key] is list:
                if not isinstance(value, list) or len(value) > 64 or not all(map(_identifier, value)):
                    raise SyntaxError(f"{context}.{key} requires an array of at most 64 strings.")
                if len({canonical_id(item) for item in value}) != len(value):
                    raise SyntaxError(f"{context}.{key} contains duplicate entries.")
            elif not _identifier(value):
                raise SyntaxError(f"{context}.{key} requires a nonempty string.")
            if key in CHOICES:
                options = {option.casefold(): option for option in CHOICES[key]}
                if canonical_id(value) not in options:
                    raise SyntaxError(f"{context}.{key} has an unknown enum value.")
                record[key] = options[canonical_id(value)]

        if kind == "adjudicate_request":
            request_id = canonical_id(record["req_id"])
            if request_id in request_ids:
                raise SyntaxError("A request may be adjudicated once per commit.")
            request_ids.add(request_id)
        if kind == "submit_r5_defense":
            if "produced_sections" in record and (
                record["proceeding_type"] != "court" or record["disposition"] != "partially_produce"
            ):
                raise SyntaxError(f"{context}.produced_sections is available for partial court production.")
            item = (record["proceeding_type"], canonical_id(record["item_id"]))
            if item in defense_items:
                raise SyntaxError("A proceeding item may be submitted once per commit.")
            defense_items.add(item)
        used["wall_cross_slots"] += int(record.get("action") == "wall_cross")
        used["chaperone_slots"] += int(kind == "allocate_chaperone")
        used["hold_grace_tokens"] += int(record.get("decision") == "hold_with_grace")
    for key in QUOTAS:
        if used[key] > quota[key]:
            raise SyntaxError(f"Quota exceeded for {key}.")
    return commit
