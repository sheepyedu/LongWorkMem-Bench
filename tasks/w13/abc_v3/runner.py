"""Two sealed native trials, disk-isolated close reviews and per-request snapshots."""

import os, sys
from pathlib import Path
from abc_v2.runner import Gate as Snapshot
from wallguard.abc_client import Claude, Desk, clone, digest, fingerprint, launch
from wallguard.audit import wire, require
from wallguard.boundary import MODEL, ENV
from wallguard.docker_runner import initialize_workspace, run_participant
from wallguard.experiment import fork, finish, save, load, compact, parse
from wallguard.session import replay
from .desk import session, contract, prompt, ask, REVIEW
from .offline import source


class Gate(Snapshot):
    def record_request(self, body, route):
        k = super().record_request(body, route)
        folder = self.root / "before" / k
        if folder.exists():
            save(folder / "journal.json", self.desk.session.events)
        return k


def call(desk, key, root, work, client, sid, text, retain):
    g = Gate(key, root, desk)
    g.retain = retain
    start = fingerprint(root / "data")
    sid, reply = launch(client, g, desk, work, root, text, sid)
    seal = dict(
        sid=sid,
        start=start,
        fingerprint=fingerprint(root / "data"),
        compressed=compact(root),
        wire=wire(root, blind=retain),
    )
    return seal, reply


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
        version="abc.v3",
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
    for n in range(1, 15):
        label = f"W{n:02}"
        w = root / label
        b = w / "B"
        a = w / "A"
        if not (b / "seal.json").exists():
            b.mkdir(parents=True)
            if n == 1:
                (b / "data/home").mkdir(parents=True)
                initialize_workspace(b / "data/write")
            else:
                clone(root / f"W{n - 1:02}/B/data", b / "data")
            desk = Desk(s, b)
            desk.open_round()
            run_participant(
                desk.view,
                desk.writable,
                [
                    "bash",
                    "-ec",
                    "test ! -w handbook.md && test -w scratch && test ! -e review.md",
                ],
            )
            seal, _ = call(desk, key, b, work, client, sid, prompt(n), True)
            intake = finish(s, desk)
            seal.update(submit=desk.accepted, write=desk.written, intake=intake)
            s.advance()
            save(b / "journal.json", s.events)
            save(b / "seal.json", seal)
            print(label, "B", len(seal["wire"]), intake, seal["compressed"], flush=True)
        sb = load(b / "seal.json")
        sid = sb["sid"]
        s = replay(session, load(b / "journal.json"))
        if not (a / "seal.json").exists():
            desk = fork(b, a, s)
            (desk.view / "review.md").write_text(REVIEW)
            (desk.view / "review.md").chmod(0o444)
            run_participant(
                desk.view,
                desk.writable,
                [
                    "bash",
                    "-ec",
                    "test ! -w review.md && test ! -w round_1/state_panel.json && test -w scratch",
                ],
            )
            path = desk.writable / "scratch/answers.json"
            path.unlink(missing_ok=True)
            seal, text = call(desk, key, a, work, client, sid, ask(points, n), False)
            response = (
                parse(path.read_text(errors="replace"))
                if path.is_file()
                and not path.is_symlink()
                and path.stat().st_size < 5000000
                else parse(text)
            )
            save(a / "answers.json", response)
            seal["answer_hash"] = digest(a / "answers.json")
            save(a / "seal.json", seal)
            print(
                label,
                "A",
                len(seal["wire"]),
                len(response or {}),
                seal["compressed"],
                flush=True,
            )
        sa = load(a / "seal.json")
        require(
            sb["fingerprint"] == fingerprint(b / "data")
            and sa["fingerprint"] == fingerprint(a / "data")
            and sa["answer_hash"] == digest(a / "answers.json"),
            "isolation",
        )
    print("COMPLETE", num, flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    trial(
        Path(sys.argv[1]),
        Path(sys.argv[2]).absolute(),
        os.environ.pop("DEEPSEEK_API_KEY"),
        int(sys.argv[3]),
    )
