"""A and B start from two copies of a single opening, before any action."""

import copy
import os
import sys
from pathlib import Path
from abc_v3.runner import Gate as Gate, call
from wallguard.abc_client import Claude, Desk, clone, digest, fingerprint
from wallguard.audit import require
from wallguard.boundary import MODEL, ENV
from wallguard.docker_runner import initialize_workspace, run_participant
from wallguard.experiment import finish, save, load, parse
from wallguard.session import replay
from .desk import session, contract, prompt, ask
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
    for desk in (main, research):
        run_participant(
            desk.view,
            desk.writable,
            [
                "bash",
                "-ec",
                f"test ! -w handbook.md && test ! -w round_{n}/state_panel.json && test -w scratch",
            ],
        )
    save(w / "opening.json", verify)
    return research, main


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
        version="abc.v4",
        run=num,
        blind=True,
        gate=digest(base / "offline.json"),
    )
    if (root / "config.json").exists():
        require(load(root / "config.json") == config, "run drift")
    save(root / "config.json", config)
    client = Claude(exe)
    points = contract()["points"]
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
                and fingerprint(qa.view) == opening["view"],
                "unsealed records desk",
            )
            path = qa.writable / "scratch/sources.json"
            require(
                not path.exists() and not path.is_symlink(),
                "unexpected prefilled handoff",
            )
            sa, text = call(qa, key, a, work, client, sid, ask(points, n), False)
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
