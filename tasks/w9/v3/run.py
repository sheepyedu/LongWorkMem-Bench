"""Freeze, run or replay Northstar's nine-desk fiscal office."""

import argparse
import hashlib
import json
from pathlib import Path
from ...codex_client import Client
from ...codex_trace import native_usage, recorded_turn, read_messages
from ..flow import save, digest
from ..run import image_id, verify_mount
from .office import init, advance, seal, operate, TOOLS
from .score import grade

SPEC = [{**spec, "name": "office_" + spec["name"]} for spec in TOOLS]


def fingerprint():
    root = Path(__file__).resolve().parents[1]
    files = [
        p
        for p in root.rglob("*")
        if p.is_file()
        and (
            p.suffix == ".py"
            or p.name in ("delegation.md", "desk.md", "Dockerfile", "requirements.txt")
        )
    ]
    files.extend(
        root.parent / p for p in ("codex_client.py", "codex_trace.py", "w1/office.py")
    )
    return hashlib.sha256(
        "".join(
            str(p.relative_to(root.parent.parent)) + digest(p) for p in sorted(files)
        ).encode()
    ).hexdigest()


def audit(run, *, spec=SPEC, evaluator=grade, extra_markers=()):
    meta = json.loads((run / "manifest.json").read_text())
    turns = []
    calls = []
    errors = []
    leaks = []
    peak = 0
    for t in range(1, 10):
        prompt = (run / "trace" / f"prompt-{t}.txt").read_text()
        recorded_turn(
            run,
            t,
            meta["thread"],
            prompt,
            [s["name"] for s in spec],
            allow_empty_resource_listing=True,
        )
        requests = {}
        types = {}
        n = 0
        desk_peak = 0
        for i, row in enumerate(read_messages(run / "trace" / f"turn-{t}.jsonl"), 1):
            m = row["message"]
            p = m.get("params", {})
            k = m.get("method")
            n = i
            if k == "thread/tokenUsage/updated":
                desk_peak = max(desk_peak, p["tokenUsage"]["last"]["inputTokens"])
            if k == "item/tool/call":
                requests[m["id"]] = (p["tool"], p["arguments"], i)
            elif (
                row["direction"] == "send" and m.get("id") in requests and "result" in m
            ):
                tool, args, start = requests.pop(m["id"])
                reply = m["result"]
                value = "\n".join(
                    c.get("text", "") for c in reply.get("contentItems", [])
                )
                try:
                    response = json.loads(value)
                except ValueError:
                    response = value
                rec = dict(
                    turn=t,
                    start_line=start,
                    end_line=i,
                    tool=tool,
                    args=args,
                    success=reply.get("success"),
                    response=response,
                )
                calls.append(rec)
                types[tool] = types.get(tool, 0) + 1
                if (
                    not rec["success"]
                    or isinstance(response, dict)
                    and isinstance(response.get("status"), int)
                    and response["status"] != 0
                ):
                    errors.append([t, start, tool])
                if any(
                    v in value
                    for v in (
                        "tasks.w9.v3.score",
                        "v3-development-expert",
                        "control_latest",
                        "scoring_receipt_private",
                        *extra_markers,
                    )
                ):
                    leaks.append([t, i, tool])
        if requests:
            raise ValueError("Unpaired business calls")
        turns.append(dict(turn=t, events=n, tools=types, peak_request_input=desk_peak))
        peak = max(peak, desk_peak)
    result = evaluator(run)
    if result != json.loads((run / "grade.json").read_text()):
        reviewed = run / "reviewed-grade.json"
        if not reviewed.is_file() or result != json.loads(reviewed.read_text()):
            raise ValueError("Frozen grade replay differs from both recorded editions")
    with (run / "audit-calls.jsonl").open("w") as f:
        for row in calls:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    summary = dict(
        turns=turns,
        events=sum(t["events"] for t in turns),
        calls=len(calls),
        transport_or_shell_errors=errors,
        private_marker_matches=leaks,
        peak_request_input=peak,
        usage=native_usage(run, meta),
    )
    save(run / "audit.json", summary)
    return summary


def live(
    run,
    receipt,
    *,
    initialise=init,
    advance_desk=advance,
    close_desk=seal,
    transact=operate,
    spec=SPEC,
    evaluator=grade,
    audit_run=audit,
    source_hash=fingerprint,
    opening=None,
    batch_tools=("office_customs_file",),
):
    accepted = json.loads(receipt.read_text())
    if not (
        accepted.get("passed")
        and accepted.get("image") == image_id()
        and accepted.get("source") == source_hash()
    ):
        raise RuntimeError("Offline acceptance does not match this office.")
    initialise(run)
    m = json.loads((run / "manifest.json").read_text())
    m.update(
        model="gpt-6.1-terra",
        effort="low",
        image=image_id(),
        source=source_hash(),
        acceptance=digest(receipt),
        harness="codex-app-server",
        status="running",
    )
    save(run / "manifest.json", m)
    try:
        with Client(
            run, m["model"], "low", single_agent=True, allow_empty_resource_listing=True
        ) as c:
            m["thread"] = c.start(
                opening
                or "Act as Northstar Holdings' group operating controller in this continuous nine-desk duty and capital engagement. Use only the office tools. Read input/Group customs delegation (the filename also has a document number). Preserve signed outcomes and your own working papers between desks.",
                spec,
                language="en",
            )
            save(run / "manifest.json", m)
            for t in range(1, 10):
                prompt = advance_desk(run, t)
                verify_mount(run, t)
                (run / "trace" / f"prompt-{t}.txt").write_text(prompt)

                def dispatch(name, args):
                    capture = None
                    if name in batch_tools:
                        observed = run / "observed-batches"
                        observed.mkdir(exist_ok=True)
                        with (run / "trace" / f"turn-{t}.jsonl").open("rb") as trace:
                            line = sum(1 for _ in trace)
                        capture = observed / f"turn-{t}-event-{line}.json"
                    return transact(
                        run, t, name.removeprefix("office_"), args, capture=capture
                    )

                answer, usage = c.turn(t, prompt, dispatch)
                (run / "trace" / f"answer-{t}.txt").write_text(answer)
                close_desk(run, t)
                m["turns"].append(
                    dict(turn=t, attempts=[t], session=m["thread"], usage=usage)
                )
                save(run / "manifest.json", m)
                print("Sealed desk", t, flush=True)
        save(run / "grade.json", evaluator(run))
        save(run / "usage.json", native_usage(run, m))
        m["status"] = "complete"
        save(run / "manifest.json", m)
        audit_run(run)
    except BaseException:
        m["status"] = "interrupted"
        save(run / "manifest.json", m)
        raise


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("accept", "live", "grade", "audit"))
    ap.add_argument("run", type=Path)
    ap.add_argument("--receipt", type=Path)
    args = ap.parse_args()
    r = args.run.resolve()
    if args.mode == "accept":
        from .release import accept

        accept(r)
    elif args.mode == "live":
        if not args.receipt:
            ap.error("live requires --receipt")
        live(r, args.receipt)
    elif args.mode == "grade":
        g = grade(r)
        print(json.dumps({k: v for k, v in g.items() if k != "atoms"}, indent=2))
    else:
        print(json.dumps(audit(r), indent=2))


if __name__ == "__main__":
    main()
