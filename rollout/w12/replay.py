"""Rebuild the business journal, verify settlement and index the native trace for a frozen run."""

import argparse
import hashlib
import json
import shutil
import tempfile
from pathlib import Path
from collections import Counter
from tasks.w12.review import inspect
from tasks.w12.desk import Desk
from tasks.w12.streams import read
from tasks.w12.settlement import settle
from tasks.w12.run import score_run
from tasks.w12.protocol import TOOLS


def verify_run(run, admission_path, images, runtime, out_dir):
    admission = json.loads(admission_path.read_text())
    raw = inspect(run)

    def digest(p):
        return hashlib.sha256(p.read_bytes()).hexdigest()

    def hstr(s):
        return hashlib.sha256(s.encode()).hexdigest()

    meta = json.loads((run / "manifest.json").read_text())
    assert meta["status"] == "complete" and len(raw) == len(meta["turns"]) == 6
    office = run / "desk"
    history = json.loads((run / "receipts.json").read_text())
    with tempfile.TemporaryDirectory() as tmp:
        desk = Desk(Path(tmp) / "replay.db")
        rebuilt = [desk.call(e["op"], e["instruction"]) for e in history]
        assert history == rebuilt
        assert desk.clock()[0] == 7
    score = json.loads((run / "score.json").read_text())
    assert score["cashbook"] == settle(rebuilt)
    with tempfile.TemporaryDirectory(prefix="gridspan-replay-") as tmp:
        copy = Path(tmp)
        copy.chmod(0o711)
        shutil.copyfile(run / "receipts.json", copy / "receipts.json")
        shutil.copytree(office / "frozen", copy / "desk/frozen")
        replayed = score_run(copy, images, runtime, admission["profit_anchors"])
        assert score == json.loads((copy / "score.json").read_text())
    assert score["contract"] == replayed
    usage = json.loads((run / "usage.json").read_text())
    journal = []
    receipts = {e["id"]: e for e in history}
    for round_number, w in enumerate(raw, 1):
        stage = "open"
        calls = []
        for e in w["events"]:
            if e["type"] != "dynamicToolCall":
                continue
            c = {k: e[k] for k in ("line", "tool", "success")}
            data = e["result"][0]["text"]
            try:
                v = json.loads(data)
            except ValueError:
                v = {}
            if not isinstance(v, dict):
                v = {}
            c.update(
                response_sha256=hstr(data),
                response_bytes=len(data.encode()),
                args_sha256=hstr(json.dumps(e["args"], sort_keys=True)),
            )
            if e["tool"] == "shell":
                c.update(
                    exit_code=v.get("exit_code"),
                    stderr_bytes=len(v.get("stderr", "").encode()),
                )
            elif e["tool"] == "read_stream":
                assert v == read(
                    round_number, stage, e["args"]["channel"], e["args"]["cursor"]
                )
                c.update(channel=e["args"]["channel"], cursor=e["args"]["cursor"])
            else:
                if "id" in v:
                    assert v == receipts[v["id"]]
                    assert v["round"] == round_number and v["stage"] == stage
                    if (
                        e["tool"] == "dispatch_and_storage"
                        and round_number == 5
                        and v["accepted"]
                    ):
                        stage = "delivery"
                c.update(
                    {
                        k: v[k]
                        for k in (
                            "id",
                            "accepted",
                            "lawful",
                            "reason",
                            "penalty",
                            "cash",
                        )
                        if k in v
                    }
                )
            calls.append(c)
        journal.append({k: v for k, v in w.items() if k != "events"} | {"calls": calls})
    requests = [
        json.loads(s)
        for s in (run / "trace/provider-requests.jsonl").read_text().splitlines()
    ]
    assert all(
        x["model"] == meta["model"] and x["tools"] == [v["name"] for v in TOOLS]
        for x in requests
    )
    resources = [
        json.loads(s) for s in (office / "resources.jsonl").read_text().splitlines()
    ]
    out = {
        "model": meta["model"],
        "harness": meta["harness"],
        "cli": meta["cli"],
        "started_at": meta["started_at"],
        "ended_at": meta["ended_at"],
        "admission_sha256": meta["admission_sha256"],
        "score": replayed,
        "calc": {
            "status": score["calc"]["status"],
            "correct_cells": score["calc"]["correct_cells"],
        },
        "profit_usd": score["cashbook"]["net_usd"],
        "audit_status": score["audit_status"],
        "receipts": len(history),
        "rounds_sealed_by_model": [t["sealed_by_operator"] for t in meta["turns"]],
        "receipts_exact_replay": True,
        "score_exact_replay": True,
        "usage": usage,
        "peak_request_input_tokens": max(
            w["peak_request_input_tokens"] for w in journal
        ),
        "provider_paths": dict(Counter(r["path"] for r in requests)),
        "peak_observed_tree_rss_bytes": max(
            r["tree_rss_peak_bytes"] for r in resources
        ),
        "windows": journal,
        "local_file_sha256": {
            str(p.relative_to(run)): digest(p)
            for p in [
                run / "manifest.json",
                run / "receipts.json",
                run / "score.json",
                run / "usage.json",
                *sorted((office / "frozen").iterdir()),
                *sorted((run / "trace").iterdir()),
            ]
        },
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "terra.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n"
    )
    (run / "per-event-review.json").write_text(
        json.dumps(raw, ensure_ascii=False, indent=2) + "\n"
    )
    print(
        "verified",
        len(history),
        sum(w["lines"] for w in journal),
        len(requests),
        replayed["total"],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("run", "admission_path", "images", "runtime", "out_dir"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    spec = json.loads(args.admission_path.read_text())
    if spec.get("edition") == "gridspan-17217-A/2.0":
        # This historical replay must keep its settlement semantics, evidence
        # registry and numerical workbook contract together.
        import subprocess
        import sys
        import tarfile
        import io
        pinned = "620e32d646946784fb43c8d8e759784ed14a5e50"
        repo = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory(prefix="gridspan-historical-") as tmp:
            source = subprocess.check_output(["git","archive",pinned,"tasks/__init__.py","tasks/w12","tasks/c8/oci.py","tasks/c8/judge/resources.py","tasks/codex_client.py","tasks/codex_provider.py","tasks/codex_trace.py","rollout/w12"],cwd=repo)
            with tarfile.open(fileobj=io.BytesIO(source)) as archive:
                archive.extractall(tmp, filter="data")
            subprocess.run([sys.executable, "-m", "rollout.w12.replay",
                            *(str(p.resolve()) for p in vars(args).values())], cwd=tmp, check=True)
    else:
        raise SystemExit("Use the edition-specific paired-trial audit for this release.")
