"""Continue an interrupted host after native CC has already completed the seat.
The gateway, tool set, secret handling and original files stay unchanged. Never
request another answer for the affected window. Rebuild receipts in order and
compare the database, then start the next window with the original client.
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import os
import shutil
import json
import subprocess
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tasks.w11.abc.runner import copy, rebuild, source, pack, sheet
from tasks.w11.abc import book as b, audit, check, facts
from tasks.w11.abc.live import load, lines, Seat, call, digest, MODEL
from tasks.w11 import flow, ledger, grade, release
from tasks.w11.codex import save


def audited_tools(raw, resp, later, events, k):
    chunks = [
        json.loads(line[5:])
        for line in resp.read_bytes().splitlines()
        if line.startswith(b"data:") and line[5:].strip().startswith(b"{")
    ]
    body = load(raw)
    msg = next(e["message"] for e in chunks if e["type"] == "message_start")
    assert msg["model"] == MODEL and body["model"] == MODEL
    decl = {v["name"] for v in body["tools"]}
    nxt = load(later)
    blocks = nxt["messages"][-2]["content"]
    results = nxt["messages"][-1]["content"]
    assert (
        nxt["messages"][-2]["role"] == "assistant"
        and nxt["messages"][-1]["role"] == "user"
    )
    starts = {
        v["index"]: v["content_block"]
        for v in chunks
        if v["type"] == "content_block_start"
    }
    ends = {v["index"] for v in chunks if v["type"] == "content_block_stop"}
    assert starts.keys() == ends == set(range(len(blocks)))
    calls = []
    for i, v in starts.items():
        assert v["type"] == blocks[i]["type"]
        if v["type"] != "tool_use":
            continue
        arg = json.loads(
            "".join(
                e["delta"].get("partial_json", "")
                for e in chunks
                if e.get("index") == i and e["type"] == "content_block_delta"
            )
            or "{}"
        )
        assert (
            v["name"] in decl
            and v["name"] == blocks[i]["name"]
            and blocks[i]["id"] == v["id"]
            and arg == blocks[i]["input"]
        )
        (answer,) = [r for r in results if r.get("tool_use_id") == v["id"]]
        value = json.loads(answer["content"][0]["text"])
        assert (
            v["name"] == "mcp__table__interrogate_desk"
            and value.get("status") == "recorded"
        )
        calls.append((v["name"].removeprefix("mcp__table__"), arg, value))
    assert calls and len(calls) == len(results)
    assert sorted(map(ledger.canonical, calls)) == sorted(
        ledger.canonical((e["tool"], e["args"], e["result"]))
        for e in events
        if e["request"] == k
    )
    return dict(
        id=k,
        status=200,
        request=digest(raw),
        response=digest(resp),
        incomplete=True,
        messages=len(body["messages"]),
        corroborated_by=later.name.split(".")[0],
        receipts=[v["receipt"] for _, _, v in calls],
        tools=["mcp__table__" + u for u, _, _ in calls],
        input=sum(
            msg["usage"].get(f, 0)
            for f in (
                "input_tokens",
                "cache_read_input_tokens",
                "cache_creation_input_tokens",
            )
        ),
    ), body


def with_partial(root, added, targets, leaves, paths, n):
    import types

    def records(path):
        todo = sorted(added, reverse=True, key=lambda p: p[0]["id"])
        for row, payload in audit.records(path):
            while todo and todo[-1][0]["id"] < row["id"]:
                yield todo.pop()
            yield row, payload
        assert not todo

    observe = types.FunctionType(
        audit.observe.__code__, dict(vars(audit), records=records)
    )
    return observe(root, targets, leaves, paths, n)


def recover(root, n, role, trial, sid, held, targets, leaves, paths):
    out = root / role
    if (out / "record.json").exists():
        return load(out / "record.json")
    events = lines(out / "tools.jsonl")
    tx = lines(out / "trace" / f"turn-{n}.jsonl")
    assert (
        tx[-1]["session_id"] == sid
        and tx[-1]["type"] == "result"
        and not tx[-1].get("is_error")
    )
    assert all(
        not isinstance(e["result"], dict)
        or e["result"].get("error") != "Technical failure."
        for e in events
    )
    folder = out / "wire"
    receipts = lines(folder / "requests.jsonl")
    omitted = []
    corroborated = []
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        dest = Path(tmp) / "wire"
        dest.mkdir()
        retained = []
        for i, record in enumerate(receipts):
            k = record["number"]
            raw = folder / (k + ".request.json")
            resp = folder / (k + ".response")
            m = load(folder / (k + ".metadata.json"))
            assert digest(raw) == m["request_sha256"] and load(raw)["model"] == MODEL
            if (
                m["status"] == 200
                and "count_tokens" not in record["route"]
                and b"message_stop" not in resp.read_bytes()[-1000:]
            ):
                later = receipts[i + 1]["number"]
                if any(e["request"] == k for e in events):
                    assert role == "B"
                    corroborated.append(
                        audited_tools(
                            raw, resp, folder / (later + ".request.json"), events, k
                        )
                    )
                    continue
                assert (
                    raw.read_bytes()
                    == (folder / (later + ".request.json")).read_bytes()
                )
                assert b"tool_use" not in resp.read_bytes()
                assert load(folder / (later + ".metadata.json"))["status"] == 200
                omitted.append(
                    dict(
                        id=k,
                        status=200,
                        incomplete=True,
                        request=digest(raw),
                        response=digest(resp),
                        native_retry=later,
                    )
                )
            else:
                retained.append(record)
                for f in folder.glob(k + ".*"):
                    os.link(f, dest / f.name)
        assert (
            len(omitted) + len(corroborated)
            == len(lines(folder / "rejections.jsonl"))
            > 0
        )
        (dest / "requests.jsonl").write_text(
            "".join(json.dumps(x) + "\n" for x in retained)
        )
        os.link(out / "tools.jsonl", Path(tmp) / "tools.jsonl")
        if role == "A":
            raw = sheet(trial.work)
            result = dict(
                sheet=raw,
                marks=facts.answers(targets, raw, n, events),
                wire=[x for x, _ in audit.records(Path(tmp))],
                verified=facts.evidence(events),
            )
            assert all(
                r["tool"] in (ledger.ASK, ledger.VERIFY)
                for r in ledger.entries(trial.private / "desk.sqlite")
                if r["window"] == n
            )
        else:
            result = with_partial(Path(tmp), corroborated, targets, leaves, paths, n)
            after = held.copy()
            posted = {}
            for e in events:
                if e["tool"] == "post_cover":
                    assert (
                        b.accept(e["args"].get("lines"), after, posted, n)
                        == e["result"]
                    )
            result.update(held=after, booked=posted, verified=facts.evidence(events))
        result["wire"] = sorted(result["wire"] + omitted, key=lambda x: x["id"])
    result.update(
        compactions=[
            e.get("compact_metadata")
            for e in tx
            if e.get("subtype") == "compact_boundary"
        ],
        archive=pack(out),
    )
    save(out / "record.json", result)
    print(
        "reconciled partial streams without a new call",
        role,
        n,
        [r["id"] for r in omitted] + [x["id"] for x, _ in corroborated],
        flush=True,
    )
    return result


def session(base, lab, native, version, start):
    os.umask(0o022)
    images = lab / "images"
    runtime = images / "runtime/crun"
    materials = lab / "releases"
    anchors = release.validate_freeze(
        lab / "admission/freeze.json", materials, runtime, images
    )["ladder"]["anchors"]
    gate = load(native / f"gate{version}.json")
    assert gate["review"] and gate["parity"] and gate["code"] == source()
    exe = Path(shutil.which("claude"))
    assert (
        digest(exe)
        == "4e4eea994ca6eb684ac161b897e1871aa286d900b57cd7a0a813c96cdc394fb9"
    )
    assert subprocess.check_output([exe, "--version"]).startswith(b"2.1.347 ")
    assert [
        (x["usage"], len(x["boundaries"])) for x in lines(native / "boundary.jsonl")
    ] == [(271999, 0), (272000, 1)]
    from types import SimpleNamespace

    original = base / f"paused-{start}"
    if not original.exists():
        (base / "desk").rename(original)
    client = base / "client"
    sid = (client / "sid").read_text()
    held = (
        load(base / f"R{start - 1:02}/seal.json")["B"]["held"]
        if start > 1
        else dict.fromkeys(b.MEMBERS, 0)
    )
    archived = ledger.entries(original / "private/desk.sqlite")
    prior = [x for x in archived if x["window"] < start]
    with flow.Trial(base / "desk", runtime, images, materials) as main:
        rebuild(main, prior, start)
        for row in archived[len(prior) :]:
            assert (
                main.rpc("call", window=start, tool=row["tool"], args=row["args"])
                == row["result"]
            )
        assert ledger.entries(main.private / "desk.sqlite") == archived
        for folder in ("work", "trace"):
            shutil.rmtree(base / "desk" / folder)
            copy(original / folder, base / "desk" / folder)
        for n in range(start, 8):
            root = base / f"R{n:02}"
            if n == start:
                view = prefix = None
                targets = b.opening(n, prior, held)
                leaves, paths = facts.graph(main.work / "inbox", n, targets)
                alt = SimpleNamespace(
                    work=root / "branch/work", private=root / "branch/private"
                )
                a = recover(root, n, "A", alt, sid, held, targets, leaves, paths)
                z = recover(root, n, "B", main, sid, held, targets, leaves, paths)
            else:
                root.mkdir(mode=0o711)
                info = main.open(n)
                board = check.board(n, info)
                prior = ledger.entries(main.private / "desk.sqlite")
                b.release(main.work / "inbox" / f"R{n:02}", n, prior, held)
                targets = b.opening(n, prior, held)
                leaves, paths = facts.graph(main.work / "inbox", n, targets)
                with flow.Trial(root / "branch", runtime, images, materials) as alt:
                    rebuild(alt, prior, n)
                    shutil.rmtree(alt.work)
                    view = copy(main.work, alt.work)
                    prefix = copy(client, root / "client")
                    for role in "AB":
                        (root / role).mkdir(mode=0o700)

                    def turn(role):
                        out = root / role
                        trial, home = (
                            (main, client) if role == "B" else (alt, root / "client")
                        )
                        seat = Seat(
                            out, trial, check.prompt(n, role, board), n, role, held
                        )
                        (out / "tools.jsonl").touch()
                        comp = call(seat, home, sid)
                        events = lines(out / "tools.jsonl")
                        if role == "A":
                            raw = sheet(trial.work)
                            result = dict(
                                sheet=raw,
                                marks=facts.answers(targets, raw, n, events),
                                wire=[x for x, _ in audit.records(out)],
                                verified=facts.evidence(events),
                            )
                            assert not seat.booked and all(
                                r["tool"] in (ledger.ASK, ledger.VERIFY)
                                for r in ledger.entries(alt.private / "desk.sqlite")
                                if r["window"] == n
                            )
                        else:
                            result = audit.observe(out, targets, leaves, paths, n)
                            result.update(
                                booked=seat.booked,
                                held=seat.held,
                                verified=facts.evidence(events),
                            )
                        result.update(compactions=comp, archive=pack(out))
                        save(out / "record.json", result)
                        return result

                    with ThreadPoolExecutor(2) as pool:
                        a, z = list(pool.map(turn, "AB"))
            main.close()
            rows = ledger.entries(main.private / "desk.sqlite")
            actual = b.grade_rows(n, targets, rows, z["booked"])
            record = dict(
                window=n,
                version=version,
                view=view,
                prefix=prefix,
                targets=targets,
                leaves=leaves,
                paths=paths,
                actual=actual,
                A=a,
                B=z,
            )
            save(root / "seal.json", record)
            held = z["held"]
            print(
                n,
                len(actual),
                sum(all(m.values()) for m in a["marks"].values()),
                sum(bool(x["B"]) for x in z["observations"].values()),
                sum(x["C"] for x in actual.values()),
                len(a["wire"]),
                len(z["wire"]),
                flush=True,
            )
            shutil.rmtree(root / "client")
    legacy = grade.replay(base / "desk", anchors, runtime, images, base / "calc")
    save(base / "score.json", legacy)
    print(legacy["total"], flush=True)


if __name__ == "__main__":
    session(
        *[Path(x).resolve() for x in sys.argv[1:4]], int(sys.argv[4]), int(sys.argv[5])
    )
