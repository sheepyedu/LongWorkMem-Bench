"""Reconcile every transport line, local command, freeze and score before human claim review."""

from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse, gzip, json, re, sqlite3
from tasks.codex_trace import native_usage, recorded_turn, read_messages
from .host.desk import PRIVATE, store
from .host.artifacts import sha, tree_hash
from .author.contract import ITEMS, final_scores


def audit(root):
    meta = json.loads((root / "run.json").read_bytes())
    rounds = []
    claims = []
    all_tools = 0
    if len(meta["turns"]) != 5:
        raise ValueError("Incomplete attendance")
    db = sqlite3.connect(root / "receipts/actions.sqlite")
    has_native = (root / "native-session.jsonl").is_file()
    sessions = sorted(root.glob("native-session*.jsonl"))
    native_rows = Counter()
    if not sessions:
        raise ValueError("Missing native history")
    for f in sessions:
        for r in read_messages(f):
            native_rows[r.get("type", "other")] += 1
    for n, turn in enumerate(meta["turns"], 1):
        stream = root / "trace" / f"turn-{n}.jsonl"
        prompt = (root / "trace" / f"prompt-{n}.txt").read_text()
        thread = turn.get("thread", meta["thread"])
        cutoff = turn.get("termination") == "operator_time_budget"
        answer_file = root / "trace" / f"answer-{n}.md"
        final = recorded_turn(
            root,
            n,
            thread,
            prompt,
            {"orbit_shell"},
            allow_empty_resource_listing=True,
            interrupted=cutoff,
        )
        if (
            final != (answer_file.read_text() if answer_file.exists() else None)
            or (final is None) != cutoff
        ):
            raise ValueError("Answer differs")
        f = root / "trace" / f"tools-{n}.jsonl"
        journal = list(read_messages(f)) if f.exists() else []
        calls = {}
        paired = 0
        count = 0
        methods = Counter()
        notes = []
        fail = []
        profile = 0
        interrupt_requests = []
        interrupted_turns = []
        for count, row in enumerate(read_messages(stream), 1):
            msg = row["message"]
            m = msg.get("method")
            p = msg.get("params", {})
            methods[m or row["direction"] + "/result"] += 1
            if (
                m == "turn/interrupt"
                and row["direction"] == "send"
                and p["threadId"] == thread
            ):
                interrupt_requests.append(p["turnId"])
            if m == "turn/completed" and p["turn"]["status"] == "interrupted":
                interrupted_turns.append(p["turn"]["id"])
            if m == "item/tool/call":
                if p["tool"] != "orbit_shell":
                    raise ValueError("Unapproved channel")
                args = p["arguments"]
                command = args.get("command") if isinstance(args, dict) else None
                calls[msg["id"]] = (command, count)
            if row["direction"] == "send" and "result" in msg:
                command, line = calls.pop(msg["id"])
                if not msg["result"]["success"]:
                    fail.append(
                        dict(
                            line=line,
                            command=str(command)[:160],
                            error=msg["result"]["contentItems"][0]["text"],
                        )
                    )
                    continue
                if paired >= len(journal):
                    raise ValueError(("Missing host tool result", n, count))
                h = journal[paired]
                paired += 1
                data = json.loads(msg["result"]["contentItems"][0]["text"])
                if command != h["command"] or data != {
                    "exit_code": h["exit"],
                    "output": h["shown"],
                }:
                    raise ValueError(("Host evidence differs", n, count))
                if any(token in h["shown"] for token in PRIVATE):
                    raise ValueError("Private marker in tool response")
                if h["exit"]:
                    fail.append(dict(line=line, exit=h["exit"], command=command[:160]))
                if "orbit-cli profile" in command:
                    profile += 1
            if m == "item/completed" and p["item"]["type"] == "agentMessage":
                text = p["item"]["text"]
                claims.append(dict(attendance=n, line=count, text=text))
                notes.append(count)
        if cutoff and (
            len(interrupt_requests) != 1 or interrupted_turns != interrupt_requests
        ):
            raise ValueError("Missing native deadline confirmation")
        if calls or paired != len(journal):
            raise ValueError(("Unmatched tool exchange", n))
        stage = json.loads((root / "stages" / f"{n}.json").read_bytes())
        src = stage["source_sha256"]
        binary = stage["binary_sha256"]
        if sha(root / "source" / (src + ".tar.gz")) != src:
            raise ValueError("Source fingerprint differs")
        if binary is not None and tree_hash(root / "releases" / f"r{n}") != binary:
            raise ValueError("Executable fingerprint differs")
        original = db.execute(
            "SELECT source,binary FROM freezes WHERE stage=?", (n,)
        ).fetchone()
        if original != (src, binary):
            raise ValueError("Freeze differs from the transactional ledger")
        rounds.append(
            dict(
                attendance=n,
                lines=count,
                methods=dict(methods),
                commands=paired,
                command_failures=fail,
                statement_lines=notes,
                source=src,
                binary=binary,
                implicit=stage["implicit"],
                build=stage["build"],
                transcript_sha256=sha(stream),
                answer_sha256=sha(answer_file) if answer_file.is_file() else None,
            )
        )
        all_tools += methods.get("item/tool/call", 0)
    usage = native_usage(root, meta)
    if all_tools != usage["tool_calls"] or usage != meta["usage"]:
        raise ValueError("Usage or command totals differ")
    grade = json.loads((root / "evaluation/grade.json").read_bytes())
    evidence = json.loads((root / "evaluation/item-evidence.json").read_bytes())
    verified = final_scores({v["item"]: v["fraction"] for v in grade["checks"]})
    if verified != grade or set(evidence) != {v.name for v in ITEMS}:
        raise ValueError("Missing or mispriced scoring evidence")
    # Re-read and validate all recorded worker measurements, including zeroes.
    measured = Counter()
    for path in sorted((root / "evaluation/measurements").glob("*/verified.json")):
        obs = json.loads(path.read_bytes())
        with gzip.open(path.parent / "native.json.gz", "rt") as f:
            event = json.load(f)
        if (
            obs["oom"] != event["oom"]
            or obs["timeout"] != event["timeout"]
            or obs["exit"] != event["exit"]
        ):
            raise ValueError("Worker status differs")
        measured[
            (
                "valid"
                if obs["final"]["valid"]
                else obs["final"].get("reason", "unspecified")
            )
        ] += 1
    report = dict(
        model=meta["model"],
        threads=len({x.get("thread", meta["thread"]) for x in meta["turns"]}),
        all_model_events=sum(v["lines"] for v in rounds),
        original_history=dict(native_rows),
        rounds=rounds,
        physical_measurements=dict(measured),
        usage=usage,
        score=grade["score"],
        score_rows=len(grade["checks"]),
    )
    store(root / "audit/transport.json", report)
    store(root / "audit/assistant-statements.json", claims)
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    a = p.parse_args()
    print(json.dumps(audit(a.run)))
