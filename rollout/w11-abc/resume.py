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
                assert not any(e["request"] == k for e in events)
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
        assert len(omitted) == len(lines(folder / "rejections.jsonl")) > 0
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
            result = audit.observe(Path(tmp), targets, leaves, paths, n)
            after = held.copy()
            posted = {}
            for e in events:
                if e["tool"] == "post_cover":
                    assert (
                        b.accept(e["args"].get("lines"), after, posted) == e["result"]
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
        "reconciled native retries without a new call",
        role,
        n,
        [r["id"] for r in omitted],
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
