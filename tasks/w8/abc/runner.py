"""Two roles from one sealed opening, with private upper-layer logs compressed by call."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
import shutil
import stat
import subprocess
import sys
import uuid
from pathlib import Path
from . import bond as b, facts, audit
from .live import call, Seat, digest, load, lines
from .. import office
from ..runtime import image_id, IMAGE, deck_hash
from ..ledger import connect, rows
from ..grade import score
from ..checks import replay
from ..validation import mount
from ..release_pack import identity
from .parity import compare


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


def text_sheet(run):
    p = run / "work/scratch/facts.json"
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 4000000:
        return ""
    return p.read_text(errors="replace")


def prepare(base, deck, version, sh, held):
    main = base / "desk"
    if sh == 1:
        office.init(main)
        (base / "client").mkdir()
        (base / "common").mkdir()
        (base / "client/desk").symlink_to(base / "common")
        (base / "sid").write_text(str(uuid.uuid4()))
    w = base / f"W{sh:02}"
    w.mkdir()
    (w / "A").mkdir()
    (w / "B").mkdir()
    office.release(main, deck, sh)
    with connect(main / "private/desk.sqlite") as con:
        prior = rows(con)
    b.release(main / "work", version, sh, prior, held)
    targets = b.opening(version, sh, prior, held)
    leaves, paths = facts.graph(main / "work", sh, targets)
    branch = w / "research"
    branch.mkdir()
    fh = copy(main / "work", branch / "work")
    copy(main / "private", branch / "private")
    h = copy(base / "client", w / "client")
    start = dict(
        view=fh, session=h, initial=held, targets=targets, leaves=leaves, paths=paths
    )
    office.save(w / "start.json", start)
    return w


def perform(base, deck, version, sh, held, image):
    w = prepare(base, deck, version, sh, held)
    main = base / "desk"
    branch = w / "research"
    mount(main, deck, sh, image)
    sid = (base / "sid").read_text()
    gate = load(w / "start.json")
    targets = gate["targets"]

    def turn(role):
        folder = main if role == "B" else branch
        client = base / "client" if role == "B" else w / "client"
        seat = Seat(w / role, folder, deck, image, sh, role, held)
        (seat.root / "tools.jsonl").touch()
        events = call(seat, client, sid)
        cmds = lines(seat.root / "tools.jsonl")
        if role == "A":
            raw = text_sheet(branch)
            wira = [z for z, _ in audit.records(seat.root)]
            result = dict(sheet=raw, marks=facts.answers(targets, raw), wire=wira)
            if any(
                c["result"].get("accepted")
                for c in cmds
                if isinstance(c["result"], dict)
            ):
                raise RuntimeError("A wrote a transaction")
        else:
            result = audit.observe(seat.root, targets, gate["leaves"], gate["paths"])
            result.update(
                transactions=[z for z in cmds if z["tool"] == "post_margin"],
                held=seat.held,
                booked=seat.booked,
            )
        result["compactions"] = events
        result["archive"] = pack(seat.root)
        office.save(seat.root / "seal.json", result)
        return result

    with ThreadPoolExecutor(2) as pool:
        a, business = list(pool.map(turn, ("A", "B")))
    office.seal(main, sh)
    with connect(main / "private/desk.sqlite") as con:
        acts = rows(con)
    final = b.settle(targets, acts, sh, business["booked"])
    row = dict(
        **gate,
        version=version,
        shift=sh,
        actual=final,
        **business,
        sheet=a["sheet"],
        marks=a["marks"],
        A_wire=a["wire"],
        A_compactions=a["compactions"],
    )
    office.save(w / "seal.json", row)
    shutil.rmtree(branch)
    shutil.rmtree(w / "client")
    print(
        base.name,
        sh,
        len(a["wire"]),
        len(business["wire"]),
        sum(all(z.values()) for z in a["marks"].values()),
        sum(x["B"] is True for x in row["observations"].values()),
        sum(v["C"] for v in final.values()),
        flush=True,
    )
    return row


def run(base, deck, version, offline):
    exe = Path(shutil.which("claude"))
    assert (
        os.environ["W8_UNPRIVILEGED"] == "1"
        and digest(exe)
        == "4e4eea994ca6eb684ac161b897e1871aa286d900b57cd7a0a813c96cdc394fb9"
    )
    assert subprocess.check_output([exe, "--version"]).startswith(b"2.1.347 ")
    assert [
        (q["usage"], len(q["boundaries"])) for q in lines(offline / "boundary.jsonl")
    ] == [(271999, 0), (272000, 1)]
    assert deck_hash(deck) == identity()["deck_sha256"]
    image = image_id(IMAGE)
    gate = load(offline / f"gate{version}.json")
    assert (
        gate["image"] == image
        and gate["review"]
        and gate["suite"]
        and gate["parity"]
        and gate["code"] == source()
    )
    base.mkdir(parents=True, exist_ok=True)
    held = dict.fromkeys(b.BA, 0)
    history = []
    for sh in range(1, 15):
        seal = base / f"W{sh:02}/seal.json"
        state = (
            load(seal)
            if seal.exists()
            else perform(base, deck, version, sh, held, image)
        )
        history.append(state)
        held = state["held"]
    desk = base / "desk"
    office.save(desk / "history.json", history)
    replay(desk)
    office.save(desk / "score.json", score(desk, {}, image))
    print(compare(desk, history), flush=True)


def source():
    root = Path(__file__).resolve().parents[1]
    return {
        str(p.relative_to(root)): digest(p)
        for p in sorted(root.rglob("*.py"))
        if "tests" not in p.parts
    }


if __name__ == "__main__":
    run(
        Path(sys.argv[1]).resolve(),
        Path(sys.argv[2]).resolve(),
        int(sys.argv[3]),
        Path(sys.argv[4]),
    )
