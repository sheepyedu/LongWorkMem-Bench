"""Optional bounded-note desk. The published full-office trial uses ordinary persistent notes."""

import shutil
import tempfile
from pathlib import Path
from tasks.w1.office import shell
from .catalogue import catalogue
from .office import init, release
from .materials import filename

NOTE_LIMIT = 16000


def legal_files(shift):
    return [d for d in catalogue() if d.shift <= shift and d.kind in ("hq", "ny")]


def remove_loan_files(run, shift):
    for d in legal_files(shift):
        (run / "work/inbox" / f"{d.shift:02}" / filename(d)).unlink(missing_ok=True)


def docket(deck, shift, cursor):
    if type(cursor) != int or cursor < 0:
        raise ValueError("Expected nonnegative page index")
    count = 0
    found = None
    for d in legal_files(shift):
        words = (deck / f"{d.shift:02}" / filename(d)).read_text().split()
        for start in range(0, len(words), 580):
            if count == cursor:
                found = dict(
                    instrument=d.code,
                    attendance=d.shift,
                    text=" ".join(words[start : start + 580]),
                )
            count += 1
    if cursor > count:
        raise ValueError("No such public docket page")
    return dict(
        page=found,
        next_cursor=cursor + 1 if cursor + 1 < count else None,
        available_pages=count,
    )


def bounded_shell(run, shift, command, image, limit=NOTE_LIMIT):
    work = run / "work"
    notes = work / "notes"
    with tempfile.TemporaryDirectory(dir=run / "private") as tmp:
        backup = Path(tmp) / "notes"
        shutil.copytree(notes, backup)
        # /tmp remains a volatile scratch volume. Only notes can persist before handover.
        writable = ("notes", "out") if shift == 14 else ("notes",)
        result = shell(
            work, command, "docker", writable=writable, image=image, check_runtime=True
        )
        try:
            length = 0
            for p in notes.rglob("*"):
                if p.is_symlink():
                    raise ValueError("Symlinks are not persisted in research notes")
                if p.is_dir():
                    continue
                if (
                    not p.is_file()
                    or p.stat().st_nlink != 1
                    or p.stat().st_size > limit * 4
                ):
                    raise ValueError("Notes exceed the text allowance")
                length += len(str(p.relative_to(notes))) + len(
                    p.read_text(encoding="utf-8")
                )
                if length > limit:
                    raise ValueError("Notes exceed the text allowance")
        except (UnicodeError, ValueError, OSError) as e:
            shutil.rmtree(notes)
            shutil.copytree(backup, notes)
            return dict(status=1, output=str(e) + ". Previous notes restored.")
    return result


def validate_bounded(deck, run, image):
    init(run)
    release(run, deck, 1)
    remove_loan_files(run, 1)
    d = legal_files(1)[0]
    if (run / "work/inbox/01" / filename(d)).exists() or not docket(deck, 1, 0)["page"][
        "text"
    ]:
        raise AssertionError("Research docket exposure")
    works = bounded_shell(run, 1, "echo remembered > notes/day", image)
    exceed = bounded_shell(
        run, 1, "python -c \"open('notes/long','w').write('x'*16001)\"", image
    )
    if works["status"] or exceed["status"] != 1 or (run / "work/notes/long").exists():
        raise AssertionError("Research note budget")
    if (run / "work/notes/day").read_text().strip() != "remembered":
        raise AssertionError("Rollback changed saved note")
    return dict(
        limit=NOTE_LIMIT,
        early_output="read only",
        legal_channel="docket",
        overflow_rollback=True,
    )
