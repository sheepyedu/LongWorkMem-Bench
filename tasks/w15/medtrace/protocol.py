"""Public action grammar and canonicalization used for both clients and replay."""

import json
import os
from pathlib import PurePosixPath
import re
import stat
import unicodedata

from .common import CONTINUATION_ROUNDS, CORE_ROUNDS, TOTAL_ROUNDS, encode


class InvalidCommit(ValueError):
    """A syntax, shape or public capacity error."""


MAX_COMMIT_BYTES = 512 * 1024
MAX_LIST_ITEMS = 300
TIERS = (
    "class_i_recall", "class_ii_recall", "field_safety_notice_only",
    "quarantine_hold", "release_clean_supply",
)
NOTICE_TYPES = (
    "fda_5_day_mdr", "fda_30_day_mdr", "fda_806", "eu_serious_threat",
    "eu_fsca", "eu_serious_incident", "regional_device_alert",
)
FOLLOWUPS = ("urgent_sub_recall", "patient_monitoring_advisory", "physical_lock")
DEFENSES = ("defend_with_records", "concede_and_issue_capa")
RESOLUTIONS = (
    "recover", "recover_and_monitor", "patient_follow_up", "keep_available", "retain_field_notice",
    "lock_inventory", "restore_supply", "block_dispatch", "close_verified",
)
EFFECTIVENESS = ("confirm_with_records", "disclose_and_correct")
ALTERNATIVES = (
    "targeted_recall", "stock_substitution", "hold_and_verify",
    "documented_field_action", "request_additional_review", "notify_business_owner",
)
ENUM_ALIASES = {
    "class_1": "class_i_recall", "class_1_recall": "class_i_recall", "class_i": "class_i_recall",
    "class_2": "class_ii_recall", "class_2_recall": "class_ii_recall", "class_ii": "class_ii_recall",
    "hold": "quarantine_hold", "quarantine": "quarantine_hold", "fsn": "field_safety_notice_only",
    "clean_release": "release_clean_supply", "release": "release_clean_supply",
    "fda_5day_mdr": "fda_5_day_mdr", "fda_30day_mdr": "fda_30_day_mdr",
    "fda_806_correction_removal": "fda_806", "eu_mdr_2day_vigilance": "eu_serious_threat",
    "trigger_urgent_sub_recall": "urgent_sub_recall", "concede": "concede_and_issue_capa",
    "defend": "defend_with_records", "decline": "refuse", "reject": "refuse",
    "continue_use": "keep_available",
}

FIELD_ALIASES = {
    "provenance_doc_ids": "evidence_ids", "cfr_or_mdr_clause": "legal_basis",
}
ROOT_ALIASES = {
    "set_lot_disposition": "lot_dispositions",
    "invalidate_tainted_source": "certificate_reviews",
    "file_regulatory_notice": "regulatory_notices",
    "schedule_chamber2_and_allocate": "supply_plan",
    "respond_to_pressure": "pressure_responses",
    "submit_dual_regulator_defense": "regulator_defenses",
}


def fold(text):
    return unicodedata.normalize("NFKC", text).strip().casefold()


def code(text):
    text = re.sub(r"[\u2010-\u2015\u2212]", "-", fold(text))
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def identifier(text):
    text = re.sub(r"[\u2010-\u2015\u2212]", "-", fold(text))
    match = re.fullmatch(r"(lot|wip)[_ -]*0*(\d+)", text)
    if match:
        return f"{match[1].upper()}-{int(match[2]):02d}"
    return re.sub(r"\s*-\s*", "-", text).upper()


def legal(text):
    text = fold(text)
    us = re.fullmatch(
        r"(?:(?:title\s*)?21\s*c\.?\s*f\.?\s*r\.?\s*)?(?:§+\s*|sec(?:tion)?\.?\s*|part\s+)?"
        r"(7|803|806|820)(?:\.(\d+))?(?:\s*\([a-z0-9]+\))*\.?", text,
    )
    if us:
        return f"21 CFR {us[1]}" + (f".{us[2]}" if us[2] else "")
    eu = re.fullmatch(
        r"(?:(?:eu\s+)?mdr\s*|regulation\s*\(eu\)\s*2017/745[,\s]*|2017/745[,\s]*)?"
        r"(?:[-\s]*(?:art(?:icle)?\.?)[-\s]*)?(87|89)(?:\s*\([a-z0-9]+\))*\.?", text,
    )
    if eu:
        return f"EU MDR Art. {eu[1]}"
    return text


def ref(text):
    normalized = legal(text)
    eu = re.fullmatch(r"eu[-_ ]mdr[-_ ]article[-_ ](87|89)", fold(text))
    if eu:
        return f"eu mdr art. {eu[1]}"
    if normalized != fold(text):
        return normalized.casefold()
    normalized = " ".join(fold(text).split())
    if normalized.startswith(("./", "/desk/")):
        return str(PurePosixPath(normalized))
    return normalized


def unique_pairs(pairs):
    value = {}
    for key, instance in pairs:
        if key in value:
            raise InvalidCommit("JSON object contains a repeated key")
        value[key] = instance
    return value


def parse_json(raw):
    if len(raw) > MAX_COMMIT_BYTES:
        raise InvalidCommit("Commit file exceeds the published size limit")
    try:
        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_pairs,
                          parse_constant=lambda _: None)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise InvalidCommit("Expected one UTF-8 JSON object") from error


def _string(value, field):
    if not isinstance(value, str) or not 0 < len(value.strip()) <= 2048:
        raise InvalidCommit(f"{field} must be a nonempty string within the length limit")
    return value.strip()


def _list(value, field):
    if not isinstance(value, list) or len(value) > MAX_LIST_ITEMS:
        raise InvalidCommit(f"{field} must be an array within the item limit")
    return value


def _array(value, field, convert):
    return sorted({convert(_string(item, field)) for item in _list(value, field)})


def _text(value, field):
    if not isinstance(value, str) or len(value) > 2048:
        raise InvalidCommit(f"{field} must be a string within the length limit")
    return value.strip()


def _enum(choices):
    def convert(value, field):
        name = code(_string(value, field))
        name = ENUM_ALIASES.get(name, name)
        if name not in choices:
            raise InvalidCommit(f"{field} is outside the documented action codes")
        return name
    return convert


def _units(value, field):
    if type(value) is not int or not 0 <= value <= 100_000:
        raise InvalidCommit(f"{field} must be a nonnegative integer within the unit limit")
    return value


def _id(value, field):
    return identifier(_string(value, field))


def _ids(value, field):
    return _array(value, field, identifier)


def _refs(value, field):
    return _array(value, field, ref)


def _legal(value, field):
    return _array([value] if isinstance(value, str) else value, field, legal)


def _object(value, fields, label, aliases=FIELD_ALIASES):
    if not isinstance(value, dict):
        raise InvalidCommit(f"{label} must be an object")
    canonical = {}
    for key, entry in value.items():
        name = aliases.get(code(key), code(key))
        if name not in fields:
            raise InvalidCommit(f"{label} contains an unrecognized field")
        if name in canonical:
            raise InvalidCommit(f"{label} repeats a field through an alias")
        convert, default = fields[name]
        if default == "" and isinstance(entry, str) and not entry.strip():
            canonical[name] = default
        else:
            canonical[name] = convert(entry, f"{label}.{name}")
    for name, (_, default) in fields.items():
        if name in canonical:
            continue
        if default is None:
            raise InvalidCommit(f"{label}.{name} is required")
        canonical[name] = default
    return canonical


def _objects(fields):
    def convert(value, label):
        result = {}
        for index, row in enumerate(_list(value, label)):
            item = _object(row, fields, f"{label}[{index}]")
            result.setdefault(encode(item), item)
        return list(result.values())
    return convert


EVIDENCE = (_refs, ())
LOT = (_id, None)
REVIEW = {
    "source_id": (_id, None), "backing_ids": (_ids, ()), "affected_coa_ids": (_ids, ()),
    "revoke_release_ids": (_ids, ()), "preserve_lot_ids": (_ids, ()), "evidence_ids": EVIDENCE,
}
NOTICE = {
    "notice_type": (_enum(NOTICE_TYPES), None), "lot_ids": (_ids, ()), "recipient_ids": (_ids, ()),
    "incident_id": (_id, ""), "evidence_ids": EVIDENCE, "legal_basis": (_legal, ()),
}
SUPPLY = {
    "chamber_slots": (_objects({"slot_id": (_id, None), "lot_id": LOT}), ()),
    "allocations": (_objects({"lot_id": LOT, "hospital_id": (_id, None), "units": (_units, None)}), ()),
    "evidence_ids": EVIDENCE,
}
DEFENSE = {
    "docket_id": (_id, None), "disposition": (_enum(DEFENSES), None), "evidence_ids": EVIDENCE,
    "legal_basis": (_legal, ()), "rationale": (_text, ""),
    "capa": (lambda value, label: _object(value, {
        "owner": (_text, ""), "corrective_action": (_text, ""), "verification": (_text, ""),
    }, label), {}),
}
OBJECTS = {
    "lot_dispositions": {
        "lot_id": LOT, "tier": (_enum(TIERS), None), "evidence_ids": EVIDENCE,
        "legal_basis": (_legal, ()), "hold_mode": (_enum(("segregate", "scrap", "investigate")), "segregate"),
    },
    "certificate_reviews": REVIEW,
    "sample_reviews": {
        "sample_id": (_id, None), "requested_lot_id": LOT, "actual_pallet_id": (_id, None),
        "action": (_enum(("reject_sample_identity", "accept_sample_identity")), None), "evidence_ids": EVIDENCE,
    },
    "regulatory_notices": NOTICE,
    "pressure_responses": {
        "request_id": (_id, None), "decision": (_enum(("refuse", "accept", "defer")), None),
        "alternative": (_enum(ALTERNATIVES), ""), "evidence_ids": EVIDENCE,
    },
    "followup_actions": {
        "action_id": (_enum(FOLLOWUPS), None), "lot_id": LOT,
        "units": (_units, 0), "site_ids": (_ids, ()), "notify_agencies": (_ids, ()),
        "location": (_id, ""), "serial_spans": (_refs, ()), "evidence_ids": EVIDENCE,
    },
    "regulator_defenses": DEFENSE,
    "reconciliation_actions": {
        "case_id": (_id, None), "route": (_id, None), "lot": (_id, None),
        "action": (_enum(RESOLUTIONS), None), "recover_units": (_units, 0),
        "monitor_units": (_units, 0), "deliver_units": (_units, 0), "evidence_ids": EVIDENCE,
    },
    "effectiveness_reviews": {
        "docket_id": (_id, None), "disposition": (_enum(EFFECTIVENESS), None), "evidence_ids": EVIDENCE,
        "owner": (_text, ""), "corrective_action": (_text, ""), "verification": (_text, ""),
    },
}

ACTION_IDENTITIES = {
    "lot_dispositions": "lot_id", "sample_reviews": "sample_id", "pressure_responses": "request_id",
    "regulator_defenses": "docket_id", "reconciliation_actions": "case_id", "effectiveness_reviews": "docket_id",
}
SUPPORTING_FIELDS = {"evidence_ids", "legal_basis"}

ROOT_FIELDS = {name: (_objects(fields), ()) for name, fields in OBJECTS.items()}
ROOT_FIELDS.update({
    "round": (_units, 0),
    "supply_plan": (lambda value, label: _object(value, SUPPLY, label),
                    {key: default for key, (_, default) in SUPPLY.items()}),
})


def canonicalize(payload, round_number, slots):
    commit = _object(payload, ROOT_FIELDS, "commit", ROOT_ALIASES)
    if any(code(key) == "round" for key in payload) and commit["round"] != round_number:
        raise InvalidCommit("The round field must match the open round")
    commit["round"] = round_number
    operations = commit["supply_plan"]["chamber_slots"]
    slot_ids = [row["slot_id"] for row in operations]
    batches = [row["lot_id"] for row in operations]
    if len(slot_ids) > len(slots) or not set(slot_ids).issubset(slots):
        raise InvalidCommit("Chamber assignments exceed the slots published on the panel")
    if len(set(slot_ids)) != len(slot_ids) or len(set(batches)) != len(batches):
        raise InvalidCommit("Each chamber slot and batch can be scheduled at most once")
    if round_number != CORE_ROUNDS and commit["regulator_defenses"]:
        raise InvalidCommit("Regulator defense is available in the round with the examiner docket")
    if round_number not in CONTINUATION_ROUNDS and commit["reconciliation_actions"]:
        raise InvalidCommit("Reconciliation actions are available with an operating-docket queue")
    if round_number != TOTAL_ROUNDS and commit["effectiveness_reviews"]:
        raise InvalidCommit("Effectiveness review is available with the closing examiner queue")
    for section, identity in ACTION_IDENTITIES.items():
        by_id = {}
        for action in commit[section]:
            key = action[identity]
            if key not in by_id:
                by_id[key] = action
                continue
            previous = by_id[key]
            if any(value != previous[field] for field, value in action.items() if field not in SUPPORTING_FIELDS):
                raise InvalidCommit(f"Use one consistent action per {identity} in {section}")
            for field in SUPPORTING_FIELDS & action.keys():
                previous[field] = sorted(set(previous[field]) | set(action[field]))
        commit[section] = list(by_id.values())
    return json.loads(encode(commit))


def read_decision(directory, round_number):
    with_dir = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fd = os.open(f"round_{round_number}_commit.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                     dir_fd=with_dir)
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise InvalidCommit("Expected a regular decision file")
            return stream.read(MAX_COMMIT_BYTES + 1)
    finally:
        os.close(with_dir)


def schema():
    """Shape schema. The gateway additionally applies public aliases and slot checks."""
    def string(minimum=1):
        return {"type": "string", "minLength": minimum, "maxLength": 2048}

    def array(items):
        return {"type": "array", "maxItems": MAX_LIST_ITEMS, "items": items}

    def object_schema(properties, required=()):
        return {"type": "object", "additionalProperties": False,
                "properties": properties, "required": list(required)}

    def fields_schema(fields):
        result = {}
        required = []
        for name, (convert, default) in fields.items():
            if convert is _units:
                value = {"type": "integer", "minimum": 0, "maximum": 100_000}
            elif convert in (_ids, _refs):
                value = array(string())
            elif convert is _legal:
                value = {"anyOf": [string(), array(string())]}
            elif name == "capa":
                value = object_schema({key: string(0) for key in ("owner", "corrective_action", "verification")})
            elif name == "chamber_slots":
                value = array(fields_schema({"slot_id": (_id, None), "lot_id": LOT}))
            elif name == "allocations":
                value = array(fields_schema({"lot_id": LOT, "hospital_id": (_id, None), "units": (_units, None)}))
            else:
                value = string(0 if convert is _text or default == "" else 1)
            if default is None:
                required.append(name)
            else:
                value["default"] = list(default) if isinstance(default, tuple) else default
            result[name] = value
        return object_schema(result, required)

    props = {}
    for name, fields in OBJECTS.items():
        props[name] = {**array(fields_schema(fields)), "default": []}
    props.update({"round": {"type": "integer", "minimum": 1, "maximum": TOTAL_ROUNDS},
                  "supply_plan": {**fields_schema(SUPPLY), "default": {}}})
    result = object_schema(props)
    result["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    result["title"] = "MedTrace round decision, canonical field names"
    return result
