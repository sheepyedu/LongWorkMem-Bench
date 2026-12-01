"""Public docket counts, proof of isolation and independent frozen-event reconstruction."""

import hashlib
import json
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
from openpyxl import load_workbook
from .cases import AUDITS, RELEASE_COUNTS
from .catalogue import KIND_COUNTS
from .dossier import PAPERS
from .instruments import INSTRUMENTS
from .scope import HOLDINGS
from .grade import verify
from .ledger import close_shift, connect, create, open_shift, postings, rows, submit
from .materials import STREAMS
from .office import save
from tasks.w1.office import shell

PRIVATE_MARKERS = (
    "W8_HOST_SCORE_KEY_7NQ",
    "W8_EXPERT_CONTROL_T4D",
    "meridian-settlement/1",
    "rolling_500w_summary",
    "keyword_script_baseline",
    "score.financial.anchor",
    "W8_REFERENCE_BRANCH_PRIVATE",
    "meridian-cash/2.0",
    "meridian-cash/2.1",
    "meridian-cash/2.2",
    "W8_CONTINUITY_PRIVATE_CHECKS",
)


def safe_public(value):
    data = value if isinstance(value, bytes) else str(value).encode()
    if any(k.encode() in data for k in PRIVATE_MARKERS):
        raise ValueError("Author-only marker appeared in public channel")


def digest_file(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def corpus(deck):
    public = json.loads((deck / "manifest.json").read_text())
    expected = {
        str(p.relative_to(deck))
        for sh in range(1, 15)
        for p in (deck / f"{sh:02}").iterdir()
    }
    assert len(public) == 420 and {r["path"] for r in public} == expected
    assert Counter(r["kind"] for r in public) == Counter(KIND_COUNTS)
    assert (
        tuple(sum(r["shift"] == sh for r in public) for sh in range(1, 15))
        == RELEASE_COUNTS
    )
    body_words = defaultdict(list)
    book_rows = 0
    for r in public:
        p = deck / r["path"]
        assert digest_file(p) == r["sha256"]
        if r["kind"] == "book":
            book = load_workbook(p, read_only=True)
            for sheet in book:
                if sheet.title != "Instructions":
                    book_rows += sheet.max_row - 1
                for row in sheet.values:
                    safe_public(str(row))
            book.close()
        else:
            text = p.read_text()
            safe_public(text)
            if r["words"] is not None:
                body_words[r["kind"]].append(len(text.split()))
    assert len(list((deck / "streams").glob("*.txt"))) == 16
    oral = sum(len(p.read_text().split()) for p in (deck / "streams").glob("*.txt"))
    assert book_rows == 11500, (book_rows, 11500)
    # Direct evidence: signed law, acquired holdings, specified proceedings and
    # receipts, plus factory and engineering exhibits actually linked to operative cases.
    direct = {*INSTRUMENTS, *PAPERS, *(x[0] for x in HOLDINGS), *(x[0] for x in AUDITS)}
    direct.update("DW-" + str(n * 13 + 40) for n in range(1, 37))
    # Required factual tickets for the disputed measurements and installed option branches.
    direct.update(
        "QC-" + str(n * 19 + 32)
        for n in (
            7,
            8,
            9,
            11,
            12,
            14,
            17,
            22,
            25,
            26,
            27,
            28,
            29,
            30,
            31,
            32,
            33,
            34,
            35,
            36,
        )
    )
    assert len(direct) == 118, len(direct)

    # Adjacent evidence is attributed by business role. The other register material
    # provides ordinary operating context. These are whole-file labels, not a memory bound.
    def adjacent_priority(r):
        k = r["code"]
        return (
            0
            if k.startswith(("PO-", "QC-", "OR-"))
            else 1
            if r["kind"] in ("hq", "ny", "brief")
            else 2
            if r["kind"] == "csv"
            and r["path"].endswith(
                (
                    "Commercial invoice register.csv",
                    "Broker signed supplements.csv",
                    "Packing and itinerary.csv",
                )
            )
            else 3
            if r["kind"] == "book"
            else 4,
            r["path"],
        )

    remain = sorted(
        [r for r in public if r["code"] not in direct], key=adjacent_priority
    )
    adjacent = {r["code"] for r in remain[:142]}
    counts = Counter()
    word_counts = Counter()
    for r in public:
        role = (
            "primary"
            if r["code"] in direct
            else "adjacent"
            if r["code"] in adjacent
            else "operating"
        )
        counts[role] += 1
        word_counts[role] += r["words"] or 0
    if counts != dict(primary=118, adjacent=142, operating=160):
        raise AssertionError(counts)
    return dict(
        files=len(public),
        per_shift=RELEASE_COUNTS,
        by_kind=KIND_COUNTS,
        words={
            k: dict(total=sum(v), median=median(v), min=min(v), max=max(v))
            for k, v in body_words.items()
        },
        total_words=sum(map(sum, body_words.values())),
        workbook_data_rows=book_rows,
        streams=len(STREAMS),
        oral_words=oral,
        roles=counts,
        role_text_words=word_counts,
    )


def replay(run):
    expected, expected_cash = verify(run)
    with tempfile.TemporaryDirectory() as temp:
        db = Path(temp) / "fresh.sqlite"
        create(db)
        for shift in range(1, 15):
            open_shift(db, shift)
            for r in expected:
                if r["shift"] == shift:
                    submit(db, shift, r["op"], r["args"])
            close_shift(db, shift)
            with connect(db) as c:
                if rows(c) != [r for r in expected if r["shift"] <= shift] or postings(
                    c
                ) != [r for r in expected_cash if r["shift"] <= shift]:
                    raise ValueError(f"Ledger replay diverged at shift {shift}")
    return dict(shifts=14, actions=len(expected), postings=len(expected_cash))


def mount(run, deck, sh, image):
    folder = run / "work"
    paths = {}
    for p in (folder / "inbox" / f"{sh:02}").iterdir():
        paths[str(p.relative_to(folder))] = digest_file(p)
    p = folder / "advices" / f"{sh:02}.json"
    paths[str(p.relative_to(folder))] = digest_file(p)
    # The authoring tree, later envelopes, host DB, capability credentials and grading files
    # are never mounted. Hash the bytes from inside the same Docker shell used by the model.
    program = """import os,pathlib,hashlib,json
from pathlib import Path
assert not any(Path(n).exists() for n in ('/var/run/docker.sock','/office/private','/office/trace','/office/grader'))
assert not os.access('/root/.codex/auth.json',os.R_OK)
assert not any(k in os.environ for k in ('OPENAI_API_KEY','ANTHROPIC_API_KEY','ARK_API_KEY'))
assert not os.access('inbox',os.W_OK)
assert all(os.access(x,os.W_OK) for x in ('out','notes','scratch'))
assert set(os.listdir('inbox'))=={f'{i:02}' for i in range(1,SHIFT+1)}
result={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [*Path(f'inbox/{SHIFT:02}').iterdir(),Path(f'advices/{SHIFT:02}.json')]}
print(hashlib.sha256(json.dumps(result,sort_keys=True).encode()).hexdigest())
""".replace("SHIFT", str(sh))
    expect = hashlib.sha256(json.dumps(paths, sort_keys=True).encode()).hexdigest()
    import time

    observations = []
    for attempt in range(8):
        r = shell(
            folder,
            "python -I - <<'PYM'\n" + program + "\nPYM",
            "docker",
            image=image,
            check_runtime=True,
            timeout=50,
        )
        observations.append([r["status"], r["output"].strip()[:250]])
        if r["status"] == 0 and r["output"].strip() == expect:
            break
        time.sleep(1)
    else:
        raise RuntimeError(
            f"Public Docker mount differs at shift {sh}: {observations[-1]}"
        )
    save(
        run / "trace" / f"mount-{sh:02}.json",
        dict(digest=expect, observed=observations),
    )
    return expect
