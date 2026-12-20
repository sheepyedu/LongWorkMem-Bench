"""Replay a sealed opening in an independent inquiry office before dispatch."""

from concurrent.futures import ThreadPoolExecutor
import sys
import uuid
from pathlib import Path
from . import book as b, facts, audit, check
from .live import call, Seat, load, lines
from .. import flow, ledger, grade, release
from ..codex import save
import hashlib
import os
import shutil
import stat
import subprocess
from .live import digest


def tree(folder):
    h = hashlib.sha256()
    for file in sorted(folder.rglob("*")):
        info = file.lstat()
        value = (
            os.readlink(file)
            if file.is_symlink()
            else digest(file)
            if stat.S_ISREG(info.st_mode)
            else "-"
        )
        h.update(str((str(file.relative_to(folder)), value)).encode())
    return h.hexdigest()


def copy(a, b):
    subprocess.run(["cp", "-a", "--", str(a), str(b)], check=True)
    sig = tree(a)
    if sig != tree(b):
        raise RuntimeError("Opening fork changed")
    return sig


def pack(root):
    filename = root / "requests.tar.zst"
    subprocess.run(
        [
            "tar",
            "-I",
            "zstd -q -4 --long=25",
            "-cf",
            str(filename),
            "-C",
            str(root),
            "wire",
            "trace",
            "tools.jsonl",
        ],
        check=True,
    )
    subprocess.run(
        ["tar", "-I", "zstd -q --long=25", "-df", str(filename), "-C", str(root)],
        check=True,
    )
    for k in ("wire", "trace"):
        shutil.rmtree(root / k)
    (root / "tools.jsonl").unlink()
    return digest(filename)


def sheet(work):
    fd = os.open(work, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        directory = os.open("scratch", os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
        try:
            try:
                file = os.open(
                    "sources.json",
                    os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW,
                    dir_fd=directory,
                )
            except OSError:
                return ""
            with os.fdopen(file, "rb") as stream:
                info = os.fstat(file)
                if not stat.S_ISREG(info.st_mode) or info.st_size > 4000000:
                    return ""
                return stream.read().decode(errors="replace")
        finally:
            os.close(directory)
    finally:
        os.close(fd)


def rebuild(alt, prior, n):
    for t in range(1, n + 1):
        alt.rpc("open", window=t)
        if t == n:
            break
        for e in prior:
            if e["window"] == t:
                assert (
                    alt.rpc("call", window=t, tool=e["tool"], args=e["args"])
                    == e["result"]
                )
        alt.rpc("close", window=t)
    alt.window = n
    assert ledger.entries(alt.private / "desk.sqlite") == prior


def source():
    return {p.name: digest(p) for p in Path(__file__).parent.glob("*.py")}


def session(base, lab, native, version):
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
    base.mkdir(mode=0o711, parents=True)
    client = base / "client"
    client.mkdir(mode=0o700)
    (base / "common").mkdir(mode=0o700)
    (client / "desk").symlink_to(base / "common")
    sid = str(uuid.uuid4())
    (client / "sid").write_text(sid)
    held = dict.fromkeys(b.MEMBERS, 0)
    with flow.Trial(base / "desk", runtime, images, materials) as main:
        for n in range(1, 8):
            root = base / f"R{n:02}"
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
                    seat = Seat(out, trial, check.prompt(n, role, board), n, role, held)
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
    session(*[Path(x).resolve() for x in sys.argv[1:4]], int(sys.argv[4]))
