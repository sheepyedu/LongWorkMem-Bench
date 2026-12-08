"""Standalone standard-library format validator; contains no task answer keys."""
import argparse
import json
from pathlib import Path
KINDS = {"draft","approve_paired","approve_ref_only","approve_orphan","withdraw","sync_from_team",
         "capacity","allocation_rule","incident_report","calibration_notice"}
TEAM_KINDS = {"draft","approve_paired","approve_ref_only","approve_orphan","withdraw","sync_from_team"}
SCHEMA = {"type":"object","required":["messages"],"message_required":["desk","msg_id","operations","reviewer_ambiguous_flag"],
          "operation_kinds":sorted(KINDS),
          "team_operation_required":["kind","status","team","scope","field","value"],
          "notice_fields":{
              "capacity":["kind","shift","capacities"],
              "allocation_rule":["kind","effective_shift","priority","tie","substitutes"],
              "incident_report":["kind","serial_band","calibration_rack","symptom","deadline"],
              "calibration_notice":["kind","record","scope","instruction"]}}
SCHEMA["notice_canonical_vocabulary"] = {
    "allocation_rule":{"priority":["season,phase,baseline","phase,season,baseline"],"tie":["oldest,team","newest,team"]},
    "incident_report":{"deadline":["before next shipment"],"symptom":["regulator drift above the published tolerance"]},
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
