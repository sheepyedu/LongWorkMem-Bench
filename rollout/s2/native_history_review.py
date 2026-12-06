"""Count client-side compactions and inspect the handover around each one."""
import argparse
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path

from tasks.s2.audit import as_native_objects


def parse_time(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def review(folder):
    config = json.loads((folder / "run.json").read_bytes())
    client_events = [row for _, row in as_native_objects(folder / "client-events.jsonl")]
    openings = [(parse_time(row["time"]), row["window"]) for row in client_events if row["kind"] == "invoke"]
    history = []
    saved_events = 0
    if config["family"] == "codex":
        sessions = list((folder / "client-home/.codex").glob("sessions/**/*.jsonl"))
        if len(sessions) != 1:
            raise ValueError("Expected one Codex persistent session")
        path = sessions[0]
        for number, event in as_native_objects(path):
            saved_events += 1
            if event.get("type") == "compacted":
                observed = parse_time(event["timestamp"])
                window = max((w for t, w in openings if t <= observed), default=0)
                history.append({"window": window, "line": number, "event": "local native compaction"})
    else:
        for path in sorted((folder / "native").glob("W*.jsonl")):
            for number, event in as_native_objects(path):
                saved_events += 1
                if event.get("subtype") in ("compact_boundary", "context_compacted"):
                    history.append({"window": int(path.name[1:3]), "line": number, "event": event["subtype"]})
    requests = {}
    route_errors = []
    for _, row in as_native_objects(folder / "gateway.jsonl"):
        if not row.get("upstream"):
            continue
        ordinal = f"{row['id']:06}"
        wire = folder / "wire" / (ordinal + ".request.json.gz")
        with gzip.open(wire, "rb") as data:
            raw = data.read()
        request = json.loads(raw)
        if row["route"] == "/v1/responses":
            requests.setdefault(row["window"], {"full_initial_contract_present": b"six-area wafer fab" in raw,
                                                "input_items": len(request["input"])})
        if row.get("error") or row.get("status") != 200:
            route_errors.append({"window": row["window"], "request": row["id"],
                                 "status": row["status"], "transport": row.get("error")})
    return {"family": config["family"], "native_history_lines_read": saved_events,
            "compactions": history, "first_response_request_per_window": requests,
            "transport_exception_rows": route_errors}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    print(json.dumps(review(args.run), indent=2))
