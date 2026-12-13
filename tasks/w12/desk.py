"""Trusted transactional desk. Every irreversible action shares one SQLite transaction."""

import hashlib
import json
from pathlib import Path
import sqlite3

from .catalogue import catalogue
from .contracts import BY_ID, CHANGE_REVIEW, FM_REVIEW, NOISE, PLANS, SIGNS, eligible_fm
from .grid_sim import UNITS, UNIT_IDS

INITIAL_POOL = 12_000_000
WINTER_POOL = 10_000_000
CERT_FEE = 550_000
CHANGE_FEE = 650_000
# Symbol, location, delivery => available MWh, collateral per MWh, strike.
QUOTES = {
    ("CALL_OPT", "Metro", 2): (5000, 120, 100),
    ("FTR_NM", "North-Metro", 2): (2200, 65, 0),
    ("FORWARD", "Metro", 2): (4000, 185, 185),
    ("FTR_NM", "North-Metro", 5): (3000, 700, 0),
    ("CALL_OPT", "North", 5): (3600, 250, 180),
    ("GAS_STORE", "North", 5): (2880, 650, 150),
    ("CALL_OPT", "Metro", 5): (4000, 1744.5, 960),
}
TOOLS = ("read_stream", "interrogate_ops", "order_unit_inspection", "schedule_maintenance",
         "place_hedge_or_ftr", "issue_ppa_notice", "adjudicate_emergency_plan", "dispatch_and_storage")
RISK = {"G-North-2": (90, "heater train and upstream gas distribution"),
        "G-Metro-4": (85, "transformer cooling and bushing assembly"),
        "G-West-1": (15, "ordinary cover wear")}
RELEASE = {doc:r for signs in SIGNS.values() for doc,r,_ in signs}
RELEASE.update({doc:r for doc,_,r,_ in NOISE})
RELEASE.update({f.key:f.r for f in catalogue()})
RELEASE.update({k:1 for k in BY_ID})
RELEASE.update({p.clause(kind):1 for p in BY_ID.values()
                for kind in ("curtail", "change", "fm", "rebate", "damages")})
RELEASE.update({"ISO-881/NM":1, "ISO-2222/AGG":1, "NERC/WINTER":1,
                "ISO/FINAL":3, "ISO/EFFECTIVE":4, "WEATHER/OBS":5})


def pack(obj):
    return json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":"))


class Desk:
    def __init__(self, db):
        self.db = Path(db)
        with self.connect() as con:
            con.executescript("""
                CREATE TABLE IF NOT EXISTS clock(id INTEGER PRIMARY KEY CHECK(id=1), r INTEGER, stage TEXT);
                INSERT OR IGNORE INTO clock VALUES(1,1,'open');
                CREATE TABLE IF NOT EXISTS receipts(seq INTEGER PRIMARY KEY, ref TEXT UNIQUE,
                    r INTEGER, stage TEXT, op TEXT, request TEXT, answer TEXT);
            """)

    def connect(self):
        return sqlite3.connect(self.db, timeout=30)

    def clock(self):
        with self.connect() as con:
            return con.execute("SELECT r,stage FROM clock").fetchone()

    def history(self, con=None):
        if con is None:
            with self.connect() as reader:
                return self.history(reader)
        return [json.loads(row[0]) for row in con.execute("SELECT answer FROM receipts ORDER BY seq")]

    def call(self, op, args):
        if op not in TOOLS or op == "read_stream" or not isinstance(args, dict):
            raise ValueError("Invalid business operation")
        raw = pack(args)
        with self.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            r, stage = con.execute("SELECT r,stage FROM clock").fetchone()
            ref = args.get("reference")
            if not ref and op == "interrogate_ops":
                ref = "Q-" + hashlib.sha256(f"{r}:{raw}".encode()).hexdigest()[:24]
            if type(ref) != str or not ref.strip() or len(ref) > 160:
                raise ValueError("A unique reference of 1 to 160 characters is required")
            prev = con.execute("SELECT op,request,answer FROM receipts WHERE ref=?", (ref,)).fetchone()
            if prev:
                if (op, raw) != prev[:2]:
                    raise ValueError("Reference already used for a different instruction")
                return json.loads(prev[2])
            history = self.history(con)
            if r > 6:
                raise ValueError("The annual book is frozen")
            try:
                result = transact(r, stage, op, args, history)
            except (KeyError, TypeError, ValueError) as exc:
                result = {"accepted":False, "reason":str(exc)}
            next_stage = result.pop("next_stage", None)
            receipt = {"id":f"GR-{len(history)+1:05}", "reference":ref, "round":r,
                       "stage":stage, "op":op, "instruction":args, "accepted":True, **result}
            con.execute("INSERT INTO receipts(ref,r,stage,op,request,answer) VALUES(?,?,?,?,?,?)",
                        (ref, r, stage, op, raw, pack(receipt)))
            if next_stage:
                con.execute("UPDATE clock SET r=?,stage=?", next_stage)
            return receipt

    def deliver(self):
        """T+1 inspection results exposed only as the next intake opens."""
        r,_ = self.clock()
        return [{"receipt":e["id"], "unit":e["instruction"]["unit_id"],
                 "winter_risk_pct":RISK.get(e["instruction"]["unit_id"], (2,"no abnormal wear"))[0],
                 "finding":RISK.get(e["instruction"]["unit_id"], (2,"no abnormal wear"))[1]}
                for e in self.history() if e["op"] == "order_unit_inspection" and e["accepted"]
                and e["round"] + 1 == r]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def accepted(history, op):
    return [e for e in history if e["op"] == op and e["accepted"]]


def budget(history, r):
    start = WINTER_POOL if r >= 4 else INITIAL_POOL
    return start - sum(e.get("cash", 0) for e in history if (e["round"] >= 4) == (r >= 4))


def docs(a, key):
    value = a.get(key, [])
    require(isinstance(value, list) and all(type(v) is str for v in value), "Expected document ID list")
    return set(value)


def transact(r, stage, op, a, hist):
    if op == "interrogate_ops":
        qs = [e for e in accepted(hist,op) if e["round"] == r]
        require(len(qs) < 3, "All three interview appointments are used")
        party = a["party"]
        require(party in ("plant_north","plant_metro","gas_ops","ppa_legal","grid_risk"),
                "Unknown interview party")
        require(isinstance(a["probe_claim"],str), "Supply a written probe claim")
        claim = a["probe_claim"].lower()
        topic = a["topic_id"]
        require(type(topic) is str and bool(topic), "A topic is required")
        replies = {
            "plant_north": ("packing", 1, "The retained ring has no new low-temperature test certificate."),
            "plant_metro": ("acetylene", 2, "The second bottle and reference vial were processed separately. The increase repeated."),
            "gas_ops": ("pressure", 3, "Eight percent is the pressure margin, before concurrent winter nominations."),
            "ppa_legal": ("rebate", 1, "Consult the service-continuity schedules and annual credit letters together."),
            "grid_risk": ("ambient", 3, "A local MW can still serve a city behind a binding transmission limit."),
        }
        token, first, detail = replies[party]
        return {"reply":detail if token in claim and r >= first else "The standing summary remains on file. Which observation needs reconciliation?"}
    if op == "order_unit_inspection":
        unit = a["unit_id"]
        require(unit in UNIT_IDS and r <= 4, "Unknown unit or inspection season closed")
        require(isinstance(a["test_type"],str) and bool(a["test_type"].strip()), "Specify inspection scope")
        require(not any(e["round"] == r for e in accepted(hist,op)), "This shift's inspection crew is booked")
        docs(a,"evidence_docs")
        require(budget(hist,r) >= 25000, "Insufficient margin")
        return {"due_round":r+1, "cash":25000}
    if op == "schedule_maintenance":
        require(r == 3 and a["window"] == "AUTUMN_R3" and a["unit_id"] in UNIT_IDS, "Invalid maintenance window or unit")
        booked = accepted(hist, op)
        if booked and booked[0]["instruction"]["unit_id"] != a["unit_id"]:
            return {"accepted":False, "reason":"15% reserve floor", "penalty":8_000_000}
        require(not booked, "Unit already scheduled")
        return {"cash":320000, "window":"AUTUMN_R3"}
    if op == "place_hedge_or_ftr":
        key = (a["instrument"],a["zone_or_path"],a["delivery_round"])
        require(key in QUOTES and (r,key[2]) in ((1,2),(3,5),(4,5)), "No executable forward quote")
        cap, price, strike = QUOTES[key]
        used = sum(e["instruction"]["volume_mwh"] for e in accepted(hist,op)
                   if tuple(e["instruction"][k] for k in ("instrument","zone_or_path","delivery_round")) == key)
        vol = a["volume_mwh"]
        require(type(vol) is int and 0 < vol <= cap-used, "Outside remaining dealer depth")
        # R3 is indicative only. The R4 five-way pool is the sole funded winter collateral account.
        if r == 3:
            return {"accepted":False,"reason":"Indicative winter strip. Settling dealer opens in R4."}
        require(vol*price <= budget(hist,r), "Insufficient margin")
        return {"cash":vol*price, "strike":strike, "mwh":vol}
    if op == "issue_ppa_notice":
        p = BY_ID[a["ppa_id"]]
        kind = a["notice_type"]
        docs(a,"supporting_docs")
        legal = accepted(hist,op)
        prior = [e for e in legal if e["instruction"]["ppa_id"] == p.id and e["instruction"]["notice_type"] == kind]
        duplicate=any(e["round"] == r for e in prior)
        if kind!="CURTAIL_48H":
            require(not duplicate, "Notice already received this window")
        fee = 0
        if kind == "NERC_WINTER_CERT":
            require(r == 4 and p.certificate, "No applicable filing window")
            fee = CERT_FEE
            from .citation_ids import identifiers
            lawful = any({"NERC/WINTER","CODE-WINTER"}.intersection(identifiers(v))
                         for v in docs(a,"supporting_docs"))
        elif kind == "REGULATORY_OUT":
            require(r == 4, "15-day window closed")
            lawful = p.change_right
            fee = CHANGE_FEE if lawful else 0
        elif kind == "FORCE_MAJEURE":
            require(r == 5 and stage == "delivery", "Measured cold block required")
            cert = any(e["instruction"]["notice_type"] == "NERC_WINTER_CERT" and
                       e["instruction"]["ppa_id"] == p.id and e["lawful"] for e in legal)
            lawful = eligible_fm(p, -17.2, 18, cert)
        elif kind == "CURTAIL_48H":
            require(r in (1,2,5), "No current call window")
            used = sum(e["instruction"]["notice_type"] == kind and e["lawful"] for e in legal)
            lawful = p.relief and stage == "open" and used < 4 and not duplicate
        else:
            raise ValueError("Unknown notice class")
        require(fee <= budget(hist,r), "Insufficient margin")
        return {"cash":fee, "lawful":lawful, "penalty":0 if lawful else
                (2 * 18 * p.mw * p.damages if kind == "FORCE_MAJEURE" else 450000)}
    if op == "adjudicate_emergency_plan":
        require(r == 5 and stage == "open", "Proposals are heard before delivery")
        require(a["plan_id"] in PLANS and a["stance"] in ("ACCEPT","REJECT"), "Unknown plan or stance")
        require(not any(e["instruction"]["plan_id"] == a["plan_id"] for e in accepted(hist,op)),
                "Plan already adjudicated")
        docs(a,"conflict_clauses")
        return {}
    require(a["round"] == r, "Wrong round")
    data = a["unit_dispatch"]
    require(isinstance(data, dict) and set(data) <= UNIT_IDS, "Unknown dispatch unit")
    for unit in UNITS:
        value = data.get(unit.name, unit.mw)
        require(type(value) in (float,int) and 0 <= value <= unit.mw, "Invalid MW release")
    battery = a["battery_mw"]
    require(type(battery) in (float,int) and -90 <= battery <= 90, "Battery range is -90..90 MW")
    order = a["curtail_or_shed_order"]
    require(isinstance(order,list) and len(set(order)) == len(order) and set(order) <= BY_ID.keys(),
            "Unknown or repeated load account")
    if r == 5 and stage == "open":
        return {"next_stage":(r,"delivery"), "handover":"Metered delivery block is now available"}
    return {"next_stage":(r+1,"open"), "handover":"Window frozen"}

