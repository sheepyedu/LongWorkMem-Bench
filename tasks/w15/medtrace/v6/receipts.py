"""Join sealed interventions. A missing stream invalidates the whole comparison."""

from pathlib import Path
import sys, json
from ..abc.release import verify, clean
from ..common import encode, read_json, digest, write_atomic
from ..abc.tree import require
from .metrics import intervention


def summarize(root, public):
    results = {}
    audit = []
    for s in (public / (root.name + "-pairs.jsonl")).read_text().splitlines():
        row = json.loads(s)
        group = intervention(row)
        if group not in ("CF1", "CF2"):
            continue
        key = row["point_id"]
        folder = root / "cf" / digest(key.encode())[:12]
        saved = folder / "results.json"
        out = read_json(saved) if saved.is_file() else {}
        modes = (
            ("repeat", "placebo", "restore")
            if group == "CF1"
            else (("execution",) if row["intent"] else ("judge",))
        )
        invalid = []
        for mode in modes:
            path = folder / mode
            if not path.exists():
                require(out.get("excluded") and not out.get("outcomes"), key)
                continue
            wire = path / "wire"
            data = read_json(wire / "audit.json")
            tr = [json.loads(l) for l in (wire / "trace").read_bytes().splitlines()]
            ack = {x["response_id"] for x in data}
            used = {x["message"]["id"] for x in tr if x["type"] == "assistant"}
            clients = wire / "client.jsonl"
            count = len(clients.read_text().splitlines()) if clients.exists() else None
            ready = (path / "turn.json").is_file()
            if ready:
                verify(wire, read_json(path / "turn.json"))
            elif not (path / "cut.json").exists():
                require(
                    tr[-1]["type"] == "result"
                    and count
                    and count > len(data)
                    and used - ack,
                    key,
                )
                verify(wire, dict(audit=data, compact=[]))
                invalid.append(mode)
            audit.append(
                dict(
                    id=key,
                    mode=mode,
                    client=count,
                    receipts=len(data),
                    unpaired=len(used - ack),
                    sealed=ready,
                )
            )
        if invalid:
            require(not out, key)
            out = dict(
                arm=group,
                target=row["object"],
                decision=row["decision"],
                excluded="unpaired client response",
                missing=invalid,
                outcomes={},
            )
        require(
            out
            and out["target"] == row["object"]
            and out["decision"] == row["decision"],
            key,
        )
        results[key] = out
    write_atomic(public / (root.name + "-interventions.json"), clean(encode(results)))
    write_atomic(public / (root.name + "-checks.json"), clean(encode(audit)))
    print(root.name, len(results), len(audit), sum(x["receipts"] for x in audit))


if __name__ == "__main__":
    summarize(*map(Path, sys.argv[1:]))
