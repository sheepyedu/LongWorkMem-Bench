"""Deterministic commercial source documents for the five C10 integration windows."""
import hashlib
import itertools
import json
import random

PORTS = tuple(f"{region}-{desk}" for region,desk in itertools.product(
    ("Alder","Bay","Cedar","Delta","Elm","Firth","Grove","Heath","Inlet","Juniper"),
    ("Cold","Express","Relay","Bond","Parcel","Bulk")))
PLANS = ("depot","crossdock","locker","linehaul","return","priority")
LINES = ("handling","fuel","rebate","reserve","insurance","exchange")
TEAMS = ("carriage","treasury","claims")
SEATS = ("originator","custodian","reviewer")
LANES = ("counter","clearing")


def rng(*key):
    return random.Random(hashlib.sha256(json.dumps(key,separators=(",",":")).encode()).digest())


def offer_id(stage, port, team):
    return f"CR-{10000+180*(stage-2)+3*PORTS.index(port)+TEAMS.index(team)}"


def docket(port,plan):
    return "B-"+hashlib.sha256(f"charter/{port}/{plan}".encode()).hexdigest()[:9].upper()


def delegates(port,plan,line,lane):
    return rng("charter",port,plan,line,lane).sample(TEAMS,3)


def supplier(stage,port,plan,line,team):
    r=rng("bid",stage,port,plan,line,team)
    cuts=sorted(r.sample(range(150,4000),2))
    bands=[]
    for floor in (0,*cuts):
        bands.append(dict(from_units=floor, rate_bp=r.randrange(20,1300), fixed_units=r.randrange(5,95),
                          free_units=r.randrange(0,75), maximum_units=r.randrange(450,2200)))
    return dict(bands=bands, method=r.choice(["slab","graduated","block"]), block_units=r.randrange(3,18), rounding=r.choice(["floor","ceiling","half-even"]),minimum_units=r.randrange(2,35))


def resolution(stage,port,plan,line,lane):
    r=rng("vote",stage,port,plan,line,lane)
    role=r.choice(SEATS)
    action=r.choices(["replace","splice","stand","reinstate","reciprocal"],[45,19,8,12 if stage>2 else 0,16])[0]
    source=r.randrange(1,stage) if action=="reinstate" else stage-1
    peer=r.choice([x for x in PORTS if x!=port]) if action=="reciprocal" else port
    start=(stage-1)*100+r.randrange(4,17)
    return dict(motion=action,seat=role,cutover=start,source_release=source,
                counterparty=docket(peer,plan),attestation=r.choice(["signed","signed","signed","signed","advisory"]))


def path_for(port,plan,line):
    return f"offers/{port}/{plan}/{line}.json"


def write_public_record(stage,port):
    """Each board record is communicated in the order and saved in the participant's archive."""
    entries=[]
    for plan,line in itertools.product(PLANS,LINES):
        case=docket(port,plan)
        if stage==1:
            entries.append(dict(account=port,product=plan,docket=case,clause=line,
                 mandate={lane:dict(zip(SEATS,delegates(port,plan,line,lane),strict=True)) for lane in LANES}))
        else:
            entries.append(dict(docket=case,clause=line,
                 resolutions={lane:resolution(stage,port,plan,line,lane) for lane in LANES}))
    return entries
