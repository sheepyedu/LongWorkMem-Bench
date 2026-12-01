"""Public-input reference policies and independent replay of every ledger checkpoint."""

import json, tempfile, sys, os, subprocess
from pathlib import Path
from collections import Counter
from openpyxl import load_workbook
from .runtime import fingerprint, image_id, deck_hash, now
from .release_pack import identity
from .validation import digest_file, mount, safe_public
from .records import verify
from .ledger import connect, create, rows, postings, submit, open_shift, close_shift
from . import office
from .office import save, seal
from .edition import MATERIAL, SCORING
from .grade import score, ideal_history
from .continuity.business import DAYS, LOTS, assessment, meter_period
from .continuity.checks import certificate_changes


def replay(run):
    a, p = verify(run)
    with tempfile.TemporaryDirectory() as td:
        db = Path(td) / "desk.sqlite"
        create(db)
        if json.loads((run / "manifest.json").read_bytes())["material"] != MATERIAL:
            raise ValueError("Mismatched W8 release")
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


def control(deck, path, policy, image, probe=False):
    from .continuity.reference import Reader

    office.init(path)
    actor = Reader(policy)
    tools = set()
    for sh, day in enumerate(DAYS, 1):
        safe_public(office.release(path, deck, sh))
        if probe:
            mount(path, deck, sh, image)

        def call(op, args):
            tools.add(op)
            r = office.dispatch(path, deck, sh, op, args, image)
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
        if probe:
            statement = call("read_stream", {"channel": "register", "cursor": sh - 1})
            if (
                statement["page"]["attendance"] != sh
                or statement["next_cursor"] is not None
            ):
                raise ValueError("Dated receipt statement was not available")
        if policy != "blank":
            actor.operate(path / "work", sh, day, call)
        seal(path, sh)
    result = score(path, {}, image)
    save(path / "grade.json", result)
    replay(path)
    if probe and tools != {t["name"] for t in office.TOOLS}:
        raise ValueError(f"Missing interface: {tools}")
    return result


def validate(deck, dest, image):
    deck = deck.resolve()
    dest.mkdir(parents=True, exist_ok=False)
    if deck_hash(deck) != identity()["deck_sha256"]:
        raise ValueError("Edition mismatch")
    iid = image_id(image)
    stats = inventory(deck)
    save(dest / "inventory.json", stats)
    effects = certificate_changes()
    save(dest / "certificate-effects.json", effects)
    results = {}
    gold = None
    for name in ("reference", "blank", "split_lab", "uniform", "no_recovery"):
        g = control(
            deck,
            dest / name,
            name,
            iid,
            probe=name == "reference",
        )
        results[name] = g["total"]
        if name == "reference":
            gold = g["checks"]
        if [(r["item"], r["max"]) for r in gold] != [
            (r["item"], r["max"]) for r in g["checks"]
        ]:
            raise ValueError("Inconsistent denominators")
        if name in ("reference", "blank") and any(
            r["passed"] != (name == "reference") for r in g["checks"]
        ):
            raise ValueError(
                (
                    name,
                    [
                        r["item"]
                        for r in g["checks"]
                        if r["passed"] != (name == "reference")
                    ][:10],
                )
            )
        print(name, g["total"], flush=True)
    if not 39.66667 < results["split_lab"] < 100:
        raise ValueError("Single-join sensitivity missing")
    test = subprocess.run(
        [
            sys.executable,
            "-m",
            "unittest",
            "discover",
            "-s",
            "tasks/w8/tests",
            "-t",
            ".",
            "-v",
        ],
        capture_output=True,
        env=dict(
            os.environ,
            W8_REFERENCE=str(dest / "reference"),
            W8_CONTROL_ROOT=str(dest),
            W8_TEST_IMAGE=iid,
            W8_DECK=str(deck),
        ),
    )
    (dest / "tests.log").write_bytes(test.stdout + test.stderr)
    test.check_returncode()
    gate = dict(
        status="passed",
        validated=now(),
        task_sha256=fingerprint(),
        deck_sha256=deck_hash(deck),
        image=iid,
        material=MATERIAL,
        scoring=SCORING,
        shifts=14,
        positive_negative=True,
        anchors={},
        inventory=stats,
        controls=results,
        atomic_checks=len(gold),
        active_amendments=len(effects),
    )
    save(dest / "acceptance.json", gate)
    return gate
