"""Single-authority transaction log, immutable releases and idempotent simulation receipts."""

from base64 import b64decode
from contextlib import closing
from hashlib import sha256
import json
import re
from pathlib import Path
import sqlite3

from .protocol import ContractError, ORDERS, QUOTAS, ZONES, WINDOW_NAMES, canonical, digest, parse_plan, validate_release

SCHEMA = """
CREATE TABLE IF NOT EXISTS receipts(
    seq INTEGER PRIMARY KEY, id TEXT NOT NULL UNIQUE, request_sha TEXT NOT NULL,
    request_body BLOB NOT NULL,
    round INTEGER NOT NULL, operation TEXT NOT NULL, debit INTEGER NOT NULL,
    reply BLOB NOT NULL, prev_sha TEXT NOT NULL, chain_sha TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS packages(sha TEXT PRIMARY KEY, files BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS frozen(round INTEGER PRIMARY KEY, sha TEXT NOT NULL REFERENCES packages(sha));
CREATE UNIQUE INDEX IF NOT EXISTS one_deployment ON receipts(round) WHERE operation='deploy';
"""


def status(db):
    active = db.execute("SELECT COUNT(*)+1 FROM frozen").fetchone()[0]
    previous = db.execute("SELECT reply FROM receipts WHERE operation='deploy' ORDER BY seq DESC LIMIT 1").fetchone()
    result = {"round":active, "finished":active==7,
              "last_production":json.loads(previous[0])["production"] if previous else None,
              "zones":{}, "remaining":0, "probe_credits_remaining":0, "windows":[]}
    if active <= 6:
        spent = db.execute("SELECT COALESCE(SUM(debit),0) FROM receipts WHERE round=?", (active,)).fetchone()[0]
        balance = QUOTAS[active-1] - spent
        result.update(remaining=balance, probe_credits_remaining=balance, windows=list(WINDOW_NAMES),
                      production_district=ZONES[active-1][-1], work_order=ORDERS[active-1])
    for zone,first,last in (("alpha",1,3),("beta",2,4),("gamma",4,6)):
        result["zones"][zone] = ("pending" if active<first else "retired" if active>last
                                else "last_shift" if active==last else "open")
    return result


class Ledger:
    def __init__(self, path, probe, deploy, handover=None, grant=None):
        self.path, self.probe, self.deploy = path, probe, deploy
        self.handover = handover
        self.grant = grant
        with closing(sqlite3.connect(path)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    def handle(self, request):
        if not isinstance(request,dict) or request.get("version") != "st/2":
            raise ContractError("unsupported request version")
        op = request.get("op")
        with closing(sqlite3.connect(self.path, timeout=600)) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            if op == "status":
                state=status(db)
                if self.grant and not state["finished"] and state["round"]>self.grant():
                    return {"round":state["round"],"finished":False,"awaiting_handover":True}
                return state
            fields = {"probe":{"zone","plan","release"},"seal":{"release"},"deploy":{"release"}}
            if not isinstance(op,str) or op not in fields or set(request) != {"op","version","round","id"} | fields[op]:
                raise ContractError("unexpected operation or fields")
            key = request["id"]
            if not isinstance(key,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{8,80}",key):
                raise ContractError("invalid request id")
            signature = digest(request)
            db.execute("BEGIN IMMEDIATE")
            saved = db.execute("SELECT request_sha,reply FROM receipts WHERE id=?",(key,)).fetchone()
            if saved:
                if saved[0]!=signature:
                    raise ContractError("request id already identifies different content")
                return json.loads(saved[1])
            state = status(db)
            turn = state["round"]
            if state["finished"] or type(request["round"]) is not int or request["round"] != turn:
                raise ContractError("shift closed or stale")
            if self.grant and turn>self.grant():
                raise ContractError("handover issued; wait for the incoming duty shift")
            files = request["release"]
            package = validate_release(files)
            db.execute("INSERT OR IGNORE INTO packages VALUES (?,?)",(package,canonical(files)))
            debit = 0
            if op == "probe":
                if request["zone"] not in ZONES[turn-1]:
                    raise ContractError("district unavailable")
                controls, excitation, inside = parse_plan(request["plan"])
                debit = 1 if inside else 2
                if debit > state["remaining"]:
                    raise ContractError("insufficient quota for admission")
                payload = (self.probe(request["zone"],request["plan"]["window_id"],controls,excitation)
                           if inside else {"measurements":[], "field_events":[], "completed_steps":0})
                payload["package_sha"] = package
                payload["district"] = request["zone"]
                payload["window_id"] = request["plan"]["window_id"]
                payload["safety_abort"] = not inside or bool(payload.get("safety_abort"))
                if payload["safety_abort"]:
                    debit=2
                    if debit>state["remaining"]:
                        raise ContractError("insufficient quota for admission")
            else:
                earlier = db.execute("SELECT files FROM packages JOIN frozen USING(sha) WHERE round=?", (turn-1,)).fetchone()
                before = json.loads(earlier[0]) if earlier else {}
                changed = sorted(k for k in before.keys() | files.keys() if before.get(k) != files.get(k))
                signatures = {k:sha256(b64decode(v)).hexdigest() for k,v in files.items()}
                if op == "deploy":
                    if db.execute("SELECT 1 FROM receipts WHERE round=? AND operation='deploy'",(turn,)).fetchone():
                        raise ContractError("deployment already issued")
                    payload = {"production":self.deploy(turn,files),"package_sha":package}
                else:
                    db.execute("INSERT INTO frozen VALUES (?,?)",(turn,package))
                    payload = {"sealed_round":turn, "next_round":turn+1 if turn<6 else None, "package_sha":package}
                    deployment = db.execute("SELECT reply FROM receipts WHERE round=? AND operation='deploy'", (turn,)).fetchone()
                    payload["production_package_sha"] = json.loads(deployment[0])["package_sha"] if deployment else None
                    payload["production_tested"] = payload["production_package_sha"] == package
                    if turn<6 and self.handover and (self.grant is None or self.grant()>=turn+1):
                        payload["delivery"] = self.handover(turn+1)
                payload["file_sha256"] = signatures
                payload["changed_files_since_previous_seal"] = changed if earlier else None
            previous = db.execute("SELECT chain_sha FROM receipts ORDER BY seq DESC LIMIT 1").fetchone()
            prev = previous[0] if previous else "0"*64
            fingerprint = digest([prev, signature, turn, op, debit, payload])
            payload["receipt"] = {"id":key,"round":turn,"debit":debit,"sha256":fingerprint}
            db.execute("INSERT INTO receipts(id,request_sha,request_body,round,operation,debit,reply,prev_sha,chain_sha) VALUES (?,?,?,?,?,?,?,?,?)",
                       (key,signature,canonical(request),turn,op,debit,canonical(payload),prev,fingerprint))
            return payload

    def verify(self):
        return self.verify_file(self.path)

    @staticmethod
    def verify_file(path):
        prev = "0"*64
        with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro", uri=True)) as db:
            sealed = {}
            for key,signature,body,turn,op,debit,reply,pre,chain in db.execute(
                    "SELECT id,request_sha,request_body,round,operation,debit,reply,prev_sha,chain_sha FROM receipts ORDER BY seq"):
                payload = json.loads(reply)
                receipt = payload.pop("receipt")
                req = json.loads(body)
                if (digest(req)!=signature or req["id"]!=key or req["round"]!=turn or req["op"]!=op or pre!=prev
                    or digest([prev,signature,turn,op,debit,payload])!=chain
                    or receipt!={"id":key,"round":turn,"debit":debit,"sha256":chain}):
                    raise ValueError("audit chain mismatch")
                if (validate_release(req["release"]) != payload["package_sha"]
                        or not db.execute("SELECT 1 FROM packages WHERE sha=?", (payload["package_sha"],)).fetchone()):
                    raise ValueError("recorded package differs from the signed request")
                if op=="seal":
                    sealed[turn] = payload["package_sha"]
                prev = chain
            if sealed != dict(db.execute("SELECT round,sha FROM frozen")):
                raise ValueError("frozen snapshot index differs from signed receipts")
            for sha,files in db.execute("SELECT sha,files FROM packages"):
                if validate_release(json.loads(files)) != sha:
                    raise ValueError("frozen release content mismatch")
        return prev
