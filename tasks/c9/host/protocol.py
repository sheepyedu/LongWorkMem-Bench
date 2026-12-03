"""Validate the public response boundary before a check interprets a participant result."""
from decimal import DecimalException
import json


class CandidateFailure(RuntimeError):
    """A deployed participant program returned an error or an unusable response."""


class BusinessRefusal(CandidateFailure):
    """An application explicitly declined a well-formed public operation."""


FIELDS={
    ("gateway","orders"):{"receipts":list},
    ("orders","pump"):{"consumed":int,"posted":int},
    ("orders","agreement"):{"proof":str},("orders","amend"):{"proof":str},
    ("orders","signed-edition"):{"authority":str,"lines":list},
    ("orders","reserve"):{"accepted":bool},
    ("ledger","fund"):{"funded":int},("ledger","sweep"):{"released":int},
    ("ledger","pool"):{"funded":int,"available":int,"reserved":int,"outstanding":int},
    ("ledger","trial"):{"accounts":dict},("ledger","receipt"):{"found":bool,"signed":bool},
    ("ledger","changes"):{"entries":list},("ledger","publish"):{"processed":int},
    ("report","statement"):{"gross":int,"fee":int,"net":int,"movements":int},
    ("price","quote"):{"gross_atoms":int,"fee_atoms":int,"net_atoms":int},
    ("dispatcher","redrive"):{"delivery_id":str},("partner","accept"):{"receipt":str},
}


def fields(data,constraints):
    if type(data) is not dict:raise CandidateFailure("expected a response object")
    for key,kind in constraints.items():
        if type(data.get(key)) is not kind:raise CandidateFailure("missing or invalid response field: "+key)


def decode(role,route,raw,*,parse_float=float):
    try:data=json.loads(raw,parse_float=parse_float,parse_constant=lambda v:(_ for _ in ()).throw(ValueError(v)))
    except (ValueError,RecursionError,DecimalException) as e:raise CandidateFailure("invalid response JSON") from e
    if (role,route) in FIELDS:
        fields(data,FIELDS[role,route])
    if (role,route)==("ledger","publish") and "deferred" in data and not isinstance(data["deferred"],list):
        raise CandidateFailure("expected deferred voucher array")
    if (role,route)==("orders","signed-edition"):
        for row in data["lines"]:
            fields(row,{"reference":str,"captured":int,"unit_minor":int,"discount_minor":int})
    if (role,route)==("dispatcher","take"):
        if type(data) is not list:raise CandidateFailure("expected leased delivery array")
        for row in data:fields(row,{"trace_ref":str,"lease":int,"payload":dict,"delivery_id":str})
    if (role,route)==("ledger","changes"):
        for row in data["entries"]:
            fields(row,{"journal_ref":str,"booking_ref":str,"source_position":int,"gross_atoms":int,"fee_atoms":int})
    if (role,route)==("ledger","trial") and not all(type(v) is int for v in data["accounts"].values()):
        raise CandidateFailure("invalid account balance")
    if (role,route)==("gateway","orders") and not all(type(v) is str and v for v in data["receipts"]):
        raise CandidateFailure("invalid admission receipt")
    return data
