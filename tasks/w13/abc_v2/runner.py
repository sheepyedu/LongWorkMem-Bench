"""Claude Code v2 real trials. Only a blind desk is mounted for shell access."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from types import SimpleNamespace

from wallguard.abc_client import (
    Claude,
    Capture,
    Desk,
    launch,
    clone,
    fingerprint,
    digest,
    read_jsonl,
)
from wallguard.docker_runner import initialize_workspace, read_commit, run_participant
from wallguard.experiment import save, load, compact, parse, inputs
from wallguard.audit import wire, require, safe
from wallguard.session import WRITABLE_ROOTS
from wallguard.protocol import SyntaxError
from wallguard.boundary import MODEL, ENV
from .cases import build, schedule, question, valid, sha, dataset
from .observe import grade_a

HERE = Path(__file__).resolve().parent


class Ticket:
    round_number = 1

    def __init__(self, case):
        self.case = case
        self.phase = "investigating"
        self.events = []

    def investigate(self, *args):
        raise ValueError("Use shell to inspect the read-only archive.")

    def submit(self, raw):
        def unique(pairs):
            if len(dict(pairs)) != len(pairs):
                raise ValueError("duplicate keys")
            return dict(pairs)

        act = json.loads(raw, object_pairs_hook=unique)
        if not valid(self.case, act):
            raise SyntaxError(
                "Check the four fields and types in the desk instructions."
            )
        self.events.append(act)
        self.phase = "committed"
        return {"status": "accepted"}


def stage(view, c):
    view.mkdir()
    for sub in WRITABLE_ROOTS:
        (view / sub).mkdir()
    for path, body in c["docs"].items():
        dest = view / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(body)
        dest.chmod(0o444)
    for folder in view.rglob("*"):
        if folder.is_dir():
            folder.chmod(0o755)
    view.chmod(0o755)


def verify_view(desk, c):
    actual = {
        str(p.relative_to(desk.view)): digest(p)
        for p in (desk.view / "archive").rglob("*")
        if p.is_file()
    }
    require(actual == {p: sha(v) for p, v in c["docs"].items()}, "changed archive")
    # Test the participant's own permissions in the same networkless image.
    out = run_participant(
        desk.view,
        desk.writable,
        [
            "bash",
            "-ec",
            "test ! -w archive && test -w scratch && find archive -type f -exec sha256sum {} +",
        ],
    )
    files = {s.split()[1]: s.split()[0] for s in out.stdout.decode().splitlines()}
    require(files == actual, "participant archive mismatch")
    return sha(json.dumps(files, sort_keys=True))


class Gate(Capture):
    def record_request(self, body, route):
        ident = super().record_request(body, route)
        with (self.root / "clock.jsonl").open("a") as f:
            f.write(json.dumps([ident, time.time_ns()]) + "\n")
        if (
            "count_tokens" not in route
            and self.retain
            and json.loads(body).get("tools")
        ):
            # A full independent snapshot before every candidate mainline request.
            root = self.root / "before" / ident
            root.mkdir(parents=True)
            clone(self.root / "data/write", root / "data/write")
            # Native clients create and remove transient locks during snapshotting.
            for _ in range(4):
                try:
                    clone(self.root / "data/home", root / "data/home")
                    break
                except (FileNotFoundError, shutil.Error):
                    shutil.rmtree(root / "data/home", ignore_errors=True)
            else:
                raise RuntimeError("unstable client files")
        return ident


def execute(c, branch, src, kind, client, key, work, prompt, restore=None):
    if (branch / "seal.json").exists():
        seal = load(branch / "seal.json")
        require(
            seal["fingerprint"] == fingerprint(branch / "data")
            and seal["prompt"] == sha(prompt),
            "seal drift",
        )
        return seal
    if branch.exists():
        raise RuntimeError(f"unsealed branch {branch}, preserve it for review")
    branch.mkdir(parents=True)
    sid = None
    if src is None:
        (branch / "data/home").mkdir(parents=True)
        initialize_workspace(branch / "data/write")
    else:
        sid = load(src / "seal.json")["sid"]
        clone(src / "data", branch / "data")
    desk = Desk(Ticket(c), branch, qa=kind in ("free", "probe"))
    desk.view = branch / "view"
    stage(desk.view, c)
    env = verify_view(desk, c)
    if kind == "main":
        (desk.writable / "decisions/round_1_commit.json").unlink(missing_ok=True)
    start = fingerprint(branch / "data")
    g = Gate(key, branch, desk, restore=restore)
    g.retain = kind == "main"
    session, result = launch(client, g, desk, work, branch, prompt, sid)
    receipt = wire(branch, blind=kind == "main")
    answer = parse(result) if desk.qa else (desk.session.events or [None])[0]
    if desk.qa and not isinstance(answer, dict):
        # A valid unwrapped JSON object with a prose prefix is audited separately.
        try:
            answer = json.JSONDecoder().raw_decode(result[result.index("{") :])[0]
        except (ValueError, TypeError):
            answer = None
    seal = dict(
        kind=kind,
        sid=session,
        answer=answer,
        start=start,
        accepted=desk.accepted,
        written=desk.written,
        compressed=compact(branch),
        receipt=receipt,
        fingerprint=fingerprint(branch / "data"),
        env=env,
        prompt=sha(prompt),
    )
    if desk.accepted:
        require(
            load(branch / "data/write/decisions/round_1_commit.json") == answer,
            "post-submit drift",
        )
    require(verify_view(desk, c) == env, "archive mutation")
    save(branch / "seal.json", seal)
    print(
        branch.relative_to(work.parent),
        kind,
        len(receipt),
        desk.accepted,
        "answer" if answer else "missing",
        flush=True,
    )
    return seal


def run(root, exe, key, n):
    root = root.resolve()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    work = root / "cli"
    work.mkdir(exist_ok=True)
    require(load(HERE / "contract.json") == dataset(), "contract drift")
    require((root.parent / "offline.json").exists(), "missing offline gate")
    gate = load(root.parent / "offline.json")
    config = dict(
        model=MODEL,
        env=ENV,
        exe=digest(exe),
        cli=subprocess.check_output([exe, "--version"], text=True).strip(),
        version="abc.v2",
        run=n,
        blind=True,
        order=schedule(n),
        source={
            x.name: digest(x)
            for x in [
                HERE / p
                for p in ("runner.py", "contract.json", "cases.py", "observe.py")
            ]
        },
    )
    require(
        config["cli"].startswith("2.1.347 ")
        and gate["source"] == config["source"]
        and gate["passed"]
        and gate["exe"] == config["exe"],
        "preflight drift",
    )
    if (root / "config.json").exists():
        require(
            load(root / "config.json") == json.loads(json.dumps(config)),
            "configuration drift",
        )
    else:
        save(root / "config.json", config)
    client = Claude(exe)
    previous = None
    for i, (pair, first) in enumerate(schedule(n)):
        prim = None
        for side in [first, not first]:
            c = build(pair, side)
            folder = root / (pair + str(int(side)))
            b = folder / "main"
            seal = execute(c, b, previous, "main", client, key, work, c["prompt"])
            if prim is None:
                prim = b
            else:
                require(
                    load(prim / "seal.json")["start"] == seal["start"],
                    "twin initial data differ",
                )
            for kind in ("free", "probe"):
                fork = execute(
                    c,
                    folder / kind,
                    b,
                    kind,
                    client,
                    key,
                    work,
                    question(c, kind == "probe"),
                )
                require(
                    fork["start"] == seal["fingerprint"] == fingerprint(b / "data"),
                    "cutoff isolation",
                )
        previous = prim
    print("COMPLETE", n, flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("base", type=Path)
    ap.add_argument("exe", type=Path)
    ap.add_argument("n", type=int, choices=[1, 2])
    args = ap.parse_args()
    os.umask(0o077)
    run(
        args.base / ("run" + str(args.n)),
        args.exe,
        os.environ.pop("DEEPSEEK_API_KEY"),
        args.n,
    )
