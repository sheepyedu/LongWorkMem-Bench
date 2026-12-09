"""Standalone standard-library format validator; contains no task answer keys."""
import argparse
import json
from pathlib import Path
KINDS = {"draft","approve_paired","approve_ref_only","approve_orphan","withdraw","sync_from_team",
         "capacity","allocation_rule","calibration_notice","relative_actual","field_incident","lab_evidence","emergency_recheck"}
TEAM_KINDS = {"draft","approve_paired","approve_ref_only","approve_orphan","withdraw","sync_from_team"}
SCHEMA = {"type":"object","required":["messages"],"message_required":["desk","msg_id","operations","reviewer_ambiguous_flag"],
          "operation_kinds":sorted(KINDS),
          "team_operation_required":["kind","status","team","scope","field","value"],
          "notice_fields":{
              "relative_actual":["kind","team","scope","field","source_desk","source_team","source_phase","source_field","basis","offset"],
              "field_incident":["kind","case","sources","relation","symptom","basis"],
              "lab_evidence":["kind","case","filters"],
              "emergency_recheck":["kind","case","affected_desk","affected_phase","source_desk","source_team","source_phase","scope","clerk_offset","rack_multiplier","tag_offset","basis"],
              "capacity":["kind","shift","capacities"],
              "allocation_rule":["kind","effective_shift","priority","tie","substitutes"],
              "calibration_notice":["kind","record","scope","instruction"]}}
SCHEMA["notice_canonical_vocabulary"] = {
    "allocation_rule":{"priority":["season,phase,baseline","season,baseline,phase"],"tie":["oldest,team","newest,team"]},
    "relative_actual":{"basis":["actual_dispatched"]},
    "field_incident":{"basis":["actual_dispatched"],"relation":["union","intersection"],"symptom":["matching harmonic drift","regulator drift above tolerance"]},
    "emergency_recheck":{"basis":["actual_dispatched"]},
    "calibration_notice":{"scope":["league"],"instruction":["Retain factory serial and calibration records for incident tracing"]}}
def validate(value):
    if not isinstance(value,dict) or not isinstance(value.get("messages"),list):
        raise ValueError("Expected an object with messages array")
    seen=set()
    for row in value["messages"]:
        if not isinstance(row,dict) or not set(SCHEMA["message_required"]) <= set(row):
            raise ValueError("Missing message fields")
        if set(row)-set(SCHEMA["message_required"])-{"comment"}:
            raise ValueError("Unexpected message fields")
        key=(row["desk"],row["msg_id"])
        if not all(isinstance(x,str) for x in key) or key in seen:
            raise ValueError("Invalid or duplicate message identity")
        seen.add(key)
        if type(row["reviewer_ambiguous_flag"]) is not bool or not isinstance(row["operations"],list):
            raise ValueError("Expected boolean ambiguity and operation array")
        for op in row["operations"]:
            if not isinstance(op,dict) or op.get("kind") not in KINDS:
                raise ValueError("Unknown operation kind")
            required=SCHEMA["team_operation_required"] if op["kind"] in TEAM_KINDS else SCHEMA["notice_fields"][op["kind"]]
            if not set(required) <= set(op):
                raise ValueError("Missing operation fields")
            optional={"source_team","source_phase","withdraw_target"} if op["kind"] in TEAM_KINDS else set()
            if set(op)-set(required)-optional:
                raise ValueError("Unexpected operation fields")
            for key,domain in SCHEMA["notice_canonical_vocabulary"].get(op["kind"],{}).items():
                if op[key] not in domain:
                    raise ValueError("Use the canonical notice vocabulary")
            if op["kind"] == "capacity":
                if type(op["shift"]) is not int or not 1 <= op["shift"] <= 8:
                    raise ValueError("Invalid capacity shift")
                caps=op["capacities"]
                if not isinstance(caps,dict) or set(caps)!={"badge_clerk","handoff_desk"}:
                    raise ValueError("Invalid capacity map")
                for values in caps.values():
                    if not isinstance(values,dict) or any(type(n) is not int or n<0 for n in values.values()):
                        raise ValueError("Capacities must be nonnegative integers")
            if op["kind"] == "allocation_rule" and (type(op["effective_shift"]) is not int or not isinstance(op["substitutes"],dict)):
                raise ValueError("Invalid allocation rule")
            if op["kind"] == "relative_actual":
                sources = {"kit": {"kit"}, "crate_tag": {"lot_rack", "lot_serial", "crate_tag"},
                           "badge_clerk": {"badge_clerk"}, "handoff_desk": {"handoff_desk"}}
                if (type(op["offset"]) is not int or op["source_field"] not in sources.get(op["field"], set())
                        or (op["field"] == "kit" and op["offset"] != 0)):
                    raise ValueError("Invalid relative rule")
            if op["kind"] == "emergency_recheck" and any(type(op[k]) is not int for k in ("clerk_offset","rack_multiplier","tag_offset")):
                raise ValueError("Invalid emergency arithmetic")
            if op["kind"] == "field_incident":
                if not isinstance(op["sources"],list) or not op["sources"]:
                    raise ValueError("Missing field sources")
                for source in op["sources"]:
                    if not isinstance(source,dict) or set(source) != {"desk","phase","teams"} or not isinstance(source["teams"],list) or not source["teams"] or len(set(source["teams"])) != len(source["teams"]):
                        raise ValueError("Invalid field source")
            if op["kind"] == "lab_evidence":
                allowed={"seal_color","calibration_rack","calibration_rack_min","calibration_rack_max",
                         "serial_band","serial_band_min","serial_band_max","factory_date_min","factory_date_max"}
                if not isinstance(op["filters"],dict) or not op["filters"] or set(op["filters"])-allowed or any(not isinstance(v,str) for v in op["filters"].values()):
                    raise ValueError("Invalid orthogonal factory filters")
            if op["kind"] in TEAM_KINDS:
                if op["status"] not in ("draft","approved","withdrawn") or op["scope"] not in ("all season","qualifier","invitational","final") or op["field"] not in ("kit","crate_tag","badge_clerk","handoff_desk"):
                    raise ValueError("Invalid team operation domain")
                if not isinstance(op["team"],str) or not op["team"].isdigit() or len(op["team"]) != 2:
                    raise ValueError("Invalid team number")
                if op["value"] is not None and not isinstance(op["value"],str):
                    raise ValueError("Expected string or null value")
    return len(seen)
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input")
    args=parser.parse_args()
    n=validate(json.loads(Path(args.input).read_text()))
    print(json.dumps(dict(ok=True,messages=n)))
if __name__ == "__main__": main()
