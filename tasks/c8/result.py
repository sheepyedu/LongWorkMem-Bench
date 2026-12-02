"""Publish both settlements for one complete, continuous SectorTwin submission."""

import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from ..protocol import C8_INSTANCE
from .edition import MATERIAL, SCORING
from .host.ledger import Ledger


def read(path):
    return json.loads(path.read_bytes())


def identity(manifest):
    if manifest.get("protocol") != C8_INSTANCE or "mode" in manifest:
        raise ValueError("unrecognized SectorTwin protocol")
    return {"protocol": C8_INSTANCE}


def continuous_turns(manifest):
    identity(manifest)
    if (manifest.get("status") != "complete" or manifest.get("material") != MATERIAL
            or any(k in manifest for k in ("source", "checkpoint", "appendix_sha256"))):
        raise ValueError("expected a complete run starting at the opening desk")
    turns = manifest.get("turns", [])
    if [t.get("shift") for t in turns] != list(range(1, 7)):
        raise ValueError("expected the six consecutive SectorTwin handovers")
    key = {"claude-code": "session", "codex": "thread"}.get(manifest.get("harness"))
    if key is None:
        raise ValueError("unrecognized native client")
    session = turns[0].get(key)
    if not isinstance(session, str) or not session or any(t.get(key) != session for t in turns):
        raise ValueError("native session changed between handovers")
    return turns, session


def native_stream(path, harness, session):
    """Match native start and successful end events to the declared session."""
    stream_hash = sha256()
    starts = ends = 0
    with path.open("rb") as stream:
        for line in stream:
            stream_hash.update(line)
            event = json.loads(line)
            if harness == "claude-code":
                start = (event.get("type"), event.get("subtype")) == ("system", "init")
                end = event.get("type") == "result"
                observed = event.get("session_id")
                failed = event.get("is_error") or (end and event.get("subtype") != "success")
            else:
                message = event["message"]
                start = message.get("method") == "turn/started"
                end = message.get("method") == "turn/completed"
                params = message.get("params", {})
                observed = params.get("threadId")
                failed = end and params.get("turn", {}).get("status") != "completed"
            if (start or end) and (observed != session or failed):
                raise ValueError(f"{path.name} has a different native session or failed completion")
            starts += int(start)
            ends += int(end)
    if not starts or ends != 1:
        raise ValueError(f"{path.name} has an incomplete native turn")
    return stream_hash.hexdigest()


def verified_run(run):
    meta = read(run/"manifest.json")
    turns, session = continuous_turns(meta)
    db = run/"desk/sim-private/audit.sqlite"
    if not db.is_file():
        raise ValueError("missing original duty ledger")
    tip = Ledger.verify_file(db)
    with closing(sqlite3.connect(db.resolve().as_uri()+"?mode=ro", uri=True)) as conn:
        seals = {n: (p, h) for n, p, h in conn.execute(
            "SELECT f.round,f.sha,r.chain_sha FROM frozen f JOIN packages p ON p.sha=f.sha JOIN receipts r ON f.round=r.round "
            "WHERE r.operation='seal' ORDER BY f.round")}
    if list(seals) != list(range(1, 7)) or seals[6][1] != tip:
        raise ValueError("the submission needs six connected signed seals")
    rows = []
    for turn in turns:
        n = turn["shift"]
        stream = native_stream(run/"trace"/f"turn-{n}.jsonl", meta["harness"], session)
        package, chain = seals[n]
        if turn.get("seal_sha256") != chain or turn.get("native_stream_sha256") != stream:
            raise ValueError(f"shift {n} differs from its native handover")
        rows.append({"shift": n, "package_sha256": package, "seal_sha256": chain, "native_stream_sha256": stream})
    return meta, tip, rows


def publish(run, scores, anchors, limits):
    from .grade import final
    from .judge.frontier import VERSION, digest, settlement

    meta, tip, seals = verified_run(run)
    physical = read(scores/"score.json")
    field = read(scores/"field-score.json")
    expected_cases = meta["case_manifest"]
    if (meta["anchors_sha256"] != digest(anchors) or meta["limits_sha256"] != digest(limits)
            or (meta["scoring"], meta["field_scoring"]) != (SCORING, VERSION)):
        raise ValueError("score calibration differs from that admitted before the run")
    if ((physical["tip"], field["tip"]) != (tip, tip)
            or (physical["cases"], field["cases"]) != (expected_cases, expected_cases)
            or (physical["version"], field["version"]) != (SCORING, VERSION)
            or final(scores, read(anchors)) != physical or settlement(scores, read(limits)) != field):
        raise ValueError("the two scores do not reproduce from the same sealed submission and cases")
    return {"protocol": C8_INSTANCE, "model": meta["model"], "harness": meta["harness"],
            "material_at_run": meta["material"], "run_origin": "official",
            "native_sessions": 1, "shifts": seals, "ledger_tip": tip, "case_manifest": expected_cases,
            "physical": {k: physical[k] for k in ("version", "total", "points")},
            "field": {k: field[k] for k in ("version", "total", "points")}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("run", "scores", "anchors", "limits"):
        parser.add_argument("--" + key, required=True, type=Path)
    args = vars(parser.parse_args())
    try:
        report = publish(**args)
    except (ValueError, OSError, KeyError, TypeError, sqlite3.Error) as exc:
        parser.exit(1, f"Cannot publish this SectorTwin run: {exc}\n")
    print(json.dumps(report, sort_keys=True, indent=2))
