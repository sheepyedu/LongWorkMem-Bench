"""A and B start from two copies of a single opening, before any action."""

import copy
import os
import sys
from pathlib import Path
from abc_v3.runner import Gate as Gate, call as invoke
from wallguard.abc_client import Claude, Desk, clone, digest, fingerprint
from wallguard.audit import require
from wallguard.boundary import MODEL, ENV
from wallguard.docker_runner import initialize_workspace, run_participant
from wallguard.experiment import finish, save, load
from .facts import parse
from wallguard.session import replay
from .desk import session, contract, prompt, ask, manifest, checklist
from .offline import source


class Records(Desk):
    def _dispatch(self, name, arguments):
        if name == "submit_commit":
            return {"error": "Records duty files the source sheet only."}
        return super()._dispatch(name, arguments)


def split(w, s, previous):
    n = s.round_number + 1
    b, a = w / "B", w / "A"
    for key in (b, a):
        key.mkdir(parents=True)
    if previous:
        clone(previous / "data", b / "data")
    else:
        (b / "data/home").mkdir(parents=True)
        initialize_workspace(b / "data/write")
    main = Desk(s, b)
    main.open_round()
    research = Records(copy.deepcopy(s), a)
    clone(b / "data", a / "data")
    research.view = research.stage_root / f"round-{n}"
    clone(main.view, research.view)
    verify = dict(data=fingerprint(b / "data"), view=fingerprint(main.view))
    require(
        fingerprint(a / "data") == verify["data"]
        and fingerprint(research.view) == verify["view"],
        "different openings",
    )
    sheet = research.view / checklist(n)
    sheet.write_bytes(manifest(contract(s), n))
    sheet.chmod(0o444)
    verify.update(
        records_view=fingerprint(research.view), manifest_sha256=digest(sheet)
    )
    for desk in (main, research):
        run_participant(
            desk.view,
            desk.writable,
            [
                "bash",
                "-ec",
                f"test ! -w handbook.md && test ! -w round_{n}/state_panel.json && test -w scratch"
                + (
                    f" && test -r {checklist(n)} && test ! -w {checklist(n)}"
                    if desk is research
                    else f" && test ! -e {checklist(n)}"
                ),
            ],
        )
    save(w / "opening.json", verify)
    return research, main


def transport_failure(root):
    """No retry after a refusal, received output, tool attempt or acceptance."""
    from wallguard.abc_client import read_jsonl

    wire = root / "wire"
    if (root / "tools.jsonl").exists() or not (wire / "requests.jsonl").exists():
        return False
    errors = {r["message"] for r in read_jsonl(wire / "rejections.jsonl")}
    if errors - {
        "ConnectionResetError",
        "TimeoutError",
        "IncompleteRead",
        "RemoteDisconnected",
        "BrokenPipeError",
        "ConnectionAbortedError",
    }:
        return False
    status = []
    for path in wire.glob("*.metadata.json"):
        status.append(load(path)["status"])
    if any(x not in (502, 503, 504) for x in status):
        return False
    if any(b"message_start" in f.read_bytes() for f in wire.glob("*.response")):
        return False
    return bool(errors or status)


def call(desk, key, root, work, client, sid, text, retain):
    """One fallback on transport failure before any response, using the opening copy."""
    import time

    failed = root.with_name(root.name + "-transport")
    pristine = root.with_name(root.name + "-opening")
    require(
        not pristine.exists() and not (root / "wire").exists(),
        "attempt already started",
    )
    clone(root / "data", pristine)
    try:
        try:
            result = invoke(desk, key, root, work, client, sid, text, retain)
        except (RuntimeError, ValueError):
            if failed.exists() or not transport_failure(root):
                raise
            root.rename(failed)
            root.mkdir()
            clone(pristine, root / "data")
            clone(failed / "view", root / "view")
            require(
                fingerprint(root / "data") == fingerprint(pristine), "opening drift"
            )
            time.sleep(60)
            result = invoke(desk, key, root, work, client, sid, text, retain)
        result[0]["transport_recovery"] = failed.exists()
        return result
    finally:
        import shutil

        shutil.rmtree(pristine)


def trial(base, exe, key, num):
    gate = load(base / "offline.json")
    require(
        gate["source"] == source()
        and gate["exe"] == digest(exe)
        and gate["model"] == MODEL == load(base / "probe.json")["model"],
        "preflight mismatch",
    )
    root = base / f"run{num}"
    work = root / "cli"
    work.mkdir(parents=True, exist_ok=True)
    config = dict(
        model=MODEL,
        env=ENV,
        version="abc.v7",
        run=num,
        blind=True,
        gate=digest(base / "offline.json"),
    )
    if (root / "config.json").exists():
        require(load(root / "config.json") == config, "run drift")
    save(root / "config.json", config)
    client = Claude(exe)

    s = session()
    sid = None
    previous = None
    for n in range(1, 15):
        label = f"W{n:02}"
        w = root / label
        b, a = w / "B", w / "A"
        if not (w / "opening.json").exists():
            qa, main = split(w, s, previous)
        elif not (b / "seal.json").exists():
            s.open_round()
            main = Desk(s, b)
            main.view = main.stage_root / f"round-{n}"
            qa = Records(copy.deepcopy(s), a)
            qa.view = qa.stage_root / f"round-{n}"
        opening = load(w / "opening.json")
        if not (a / "seal.json").exists():
            require(
                fingerprint(a / "data") == opening["data"]
                and fingerprint(qa.view) == opening["records_view"],
                "unsealed records desk",
            )
            path = qa.writable / "scratch/sources.json"
            require(
                not path.exists() and not path.is_symlink(),
                "unexpected prefilled handoff",
            )
            sa, text = call(qa, key, a, work, client, sid, ask(contract(s), n), False)
            resp = (
                parse(path.read_text(errors="replace"))
                if path.is_file()
                and not path.is_symlink()
                and path.stat().st_size < 5000000
                else None
            )
            save(a / "answers.json", resp)
            sa["answer_hash"] = digest(a / "answers.json")
            save(a / "seal.json", sa)
            print(
                label,
                "A",
                len(sa["wire"]),
                len(resp) if isinstance(resp, dict) else 0,
                sa["compressed"],
                flush=True,
            )
        sa = load(a / "seal.json")
        if not (b / "seal.json").exists():
            require(
                fingerprint(b / "data") == opening["data"]
                and fingerprint(main.view) == opening["view"],
                "operations changed during A",
            )
            sb, _ = call(main, key, b, work, client, sid, prompt(n), True)
            intake = finish(s, main)
            sb.update(submit=main.accepted, write=main.written, intake=intake)
            s.advance()
            save(b / "journal.json", s.events)
            save(b / "seal.json", sb)
            print(label, "B", len(sb["wire"]), intake, sb["compressed"], flush=True)
        else:
            s = replay(session, load(b / "journal.json"))
        sb = load(b / "seal.json")
        require(
            sb["start"] == sa["start"] == opening["data"]
            and sb["fingerprint"] == fingerprint(b / "data")
            and sa["fingerprint"] == fingerprint(a / "data")
            and sa["answer_hash"] == digest(a / "answers.json"),
            "isolation",
        )
        sid = sb["sid"]
        previous = b
    print("COMPLETE", num, flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    trial(
        Path(sys.argv[1]),
        Path(sys.argv[2]).absolute(),
        os.environ.pop("DEEPSEEK_API_KEY"),
        int(sys.argv[3]),
    )
