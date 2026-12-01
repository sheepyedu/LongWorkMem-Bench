"""Build, validate, run and replay Meridian continuity edition."""

import argparse, json, sys, tarfile, tempfile
from pathlib import Path
from collections import Counter
from openpyxl import load_workbook
from ..run import deck_hash, image_id, now, live as native_live, IMAGE, fingerprint
from ..ledger import connect, create, rows, postings, submit, open_shift, close_shift
from ..validation import digest_file, mount, safe_public
from ..office import save
from ..grade import verify
from .business import MATERIAL, SCORING, DAYS, LOTS, DEEDS, meter_period, assessment
from .office import init, release, dispatch, seal, TOOLS
from .grade import score, ideal_history

ROOT = Path(__file__).resolve().parent
CONTEXT = "You operate Meridian Global Trade's customs desk over fourteen attendances. Read MCU-01 and the Special schedule and account operating circular. Both the ordinary and supplementary duties are payable. Use the Meridian tools to transact, collect oral evidence and read the office. Keep working notes as needed and carry your decisions across attendances. All business is in English."


def identity():
    return json.loads((ROOT / "identity.json").read_text())


def install(dest):
    from ..release_pack import install as ordinary

    if dest.exists():
        raise FileExistsError(dest)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        w = Path(tmp) / "deck"
        ordinary(w)
        src = ROOT / "office.tar.gz"
        info = identity()
        if digest_file(src) != info["archive_sha256"]:
            raise ValueError("Continuity office archive mismatch")
        with tarfile.open(src) as t:
            t.extractall(w, filter="data")
        if deck_hash(w) != info["deck_sha256"]:
            raise ValueError("Continuity office identity mismatch")
        w.rename(dest)


def replay(run):
    a, p = verify(run)
    with tempfile.TemporaryDirectory() as td:
        db = Path(td) / "desk.sqlite"
        create(db)
        with connect(db) as c:
            edition = json.loads((run / "manifest.json").read_bytes())["material"]
            if edition == "meridian-continuity-en/2.2":
                from ..v22.office import init_database

                init_database(c)
            elif edition in (
                "meridian-continuity-en/2.0",
                "meridian-continuity-en/2.1",
            ):
                c.execute(
                    "pragma user_version=21"
                    if edition == "meridian-continuity-en/2.1"
                    else "pragma user_version=2"
                )
            else:
                raise ValueError("Unknown continuity material edition")
        for sh in range(1, 15):
            open_shift(db, sh)
            for r in a:
                if r["shift"] == sh:
                    submit(db, sh, r["op"], r["args"])
            close_shift(db, sh)
            with connect(db) as c:
                if rows(c) != [r for r in a if r["shift"] <= sh] or postings(c) != [
                    r for r in p if r["shift"] <= sh
                ]:
                    raise ValueError(f"Ledger diverged on attendance {sh}")
    return dict(actions=len(a), postings=len(p), shifts=14)


def inventory(deck):
    reg = json.loads((deck / "manifest.json").read_text())
    counts = Counter()
    book_rows = words = 0
    for r in reg:
        p = deck / r["path"]
        assert digest_file(p) == r["sha256"]
        counts[r["kind"]] += 1
        if r["kind"] == "book":
            wb = load_workbook(p, read_only=True)
            for s in wb:
                if s.title != "Instructions":
                    book_rows += s.max_row - 1
            wb.close()
        else:
            data = p.read_bytes()
            safe_public(data)
            if r["words"] is not None:
                words += len(data.decode().split())
    streams = list((deck / "streams").glob("*.txt"))
    for p in streams:
        safe_public(p.read_bytes())
    # Unique source rows actually selected for sale calculations over all realized legal periods.
    relevant = set()
    periods = set()
    ideal = ideal_history()
    for x in LOTS:
        m = assessment(x, ideal)["method"]
        n = x.shift - 1
        for i in range(n + 1) if m == "cumulative" else range(max(0, n - 1), n + 1):
            periods.add((x.case, i))
            active = {
                r.production: r
                for r in meter_period(x.case, i)
                if r.status != "proposed"
            }
            for r in active.values():
                if r.status != "void" and r.purpose == "sale":
                    relevant.update(
                        (
                            ("dispatch", r.production, r.revision),
                            ("acceptance", r.inspection, r.revision),
                            ("routing", r.production, 0),
                        )
                    )
    assert (
        len(reg) == len({r["path"] for r in reg}) == 1100
        and 1_300_000 <= words <= 1_600_000
        and 80_000 <= book_rows <= 100_000
        and len(relevant) >= 15_000
        and len(streams) == 30
    )
    return dict(
        files=len(reg),
        by_kind=counts,
        words=words,
        workbook_rows=book_rows,
        distinct_sale_source_rows=len(relevant),
        distinct_closed_meter_periods=len(periods),
        streams=len(streams),
        stream_words=sum(len(p.read_text().split()) for p in streams),
    )


def control(deck, path, policy, image, probe=False, edition=None):
    from .reference import Reader

    io = edition or sys.modules[__name__]
    io.init(path)
    actor = Reader(policy, revised=edition is not None)
    tools = set()
    for sh, day in enumerate(DAYS, 1):
        safe_public(io.release(path, deck, sh))
        if probe:
            mount(path, deck, sh, image)

        def call(op, args):
            tools.add(op)
            r = io.dispatch(path, deck, sh, op, args, image)
            safe_public(r)
            return r

        if probe:
            ans = call(
                "shell",
                {"command": "python -c 'import openpyxl;print(openpyxl.__version__)'"},
            )
            assert ans["status"] == 0 and "3.1.5" in ans["output"]
            for ch in ("hearings", "briefings", "bulletins", "committee"):
                call("read_stream", {"channel": ch, "cursor": 0})
        if probe and getattr(io, "MATERIAL", "") == "meridian-continuity-en/2.2":
            statement = call("read_stream", {"channel": "register", "cursor": sh - 1})
            if (
                statement["page"]["attendance"] != sh
                or statement["next_cursor"] is not None
            ):
                raise ValueError("Dated receipt statement was not available")
        if policy != "blank":
            actor.operate(path / "work", sh, day, call)
        seal(path, sh)
    result = io.score(path, {}, image)
    save(path / "grade.json", result)
    replay(path)
    if probe and tools != {t["name"] for t in io.TOOLS}:
        raise ValueError(f"Missing interface: {tools}")
    return result


def validate(deck, dest, image):
    import subprocess

    iid = image_id(image)
    dest.mkdir(parents=True, exist_ok=False)
    stats = inventory(deck)
    save(dest / "inventory.json", stats)
    report = {}
    for name in ("reference", "blank", "uniform", "no_recovery"):
        g = control(deck, dest / name, name, iid, probe=name == "reference")
        report[name] = g["total"]
        if name in ("reference", "blank"):
            failures = [a for a in g["checks"] if a["passed"] != (name == "reference")]
            if failures:
                raise ValueError(("Control misses", name, len(failures), failures[:4]))
        print(name, g["total"], flush=True)
    if report["no_recovery"] >= 90 or report["uniform"] >= 97:
        raise ValueError(report)
    data = subprocess.run(
        [
            sys.executable,
            "-m",
            "unittest",
            "discover",
            "-s",
            "tasks/w8/continuity/tests",
            "-t",
            ".",
            "-v",
        ],
        capture_output=True,
    )
    (dest / "tests.log").write_bytes(data.stdout + data.stderr)
    data.check_returncode()
    gate = dict(
        status="passed",
        validated=now(),
        task_sha256=fingerprint(),
        deck_sha256=deck_hash(deck),
        material=MATERIAL,
        scoring=SCORING,
        image=iid,
        shifts=14,
        positive_negative=True,
        anchors={},
        controls=report,
        inventory=stats,
        atomic_checks=len(g["checks"]),
    )
    save(dest / "acceptance.json", gate)
    return gate


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("install", "validate", "live", "replay"))
    p.add_argument("path", type=Path)
    p.add_argument("dest", type=Path, nargs="?")
    p.add_argument("acceptance", type=Path, nargs="?")
    p.add_argument("--image", default=IMAGE)
    a = p.parse_args()
    if a.action == "install":
        install(a.path.resolve())
    elif a.action == "validate":
        print(validate(a.path.resolve(), a.dest.resolve(), a.image))
    elif a.action == "live":
        print(
            native_live(
                a.path.resolve(),
                a.dest.resolve(),
                a.acceptance.resolve(),
                a.image,
                edition=sys.modules[__name__],
            )
        )
    else:
        print(replay(a.path.resolve()))


if __name__ == "__main__":
    main()
