"""Recover the public release from private immutable submission history."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import NamedTemporaryFile

from .intake import ROUNDS
from tasks.c12.upstream import ROOT
from tasks.c12.workstation import assemble, fixture_mode


def write_atomic(path, data, mode):
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            tmp.chmod(mode)
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def release_files(stage):
    base = ROOT / "materials" / stage
    return [(p.relative_to(base), p) for p in sorted(base.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"]


def expected_stage(db):
    if not db.exists():
        return "R1"
    with closing(sqlite3.connect(db)) as cx:
        if not cx.execute("SELECT 1 FROM sqlite_master WHERE name='snapshots'").fetchone():
            return "R1"
        decisions = dict((s, valid or attempts >= 3) for s, valid, attempts in cx.execute(
            "SELECT stage,MAX(manifest_valid),COUNT(*) FROM snapshots WHERE phase='round' GROUP BY stage"))
    for stage in ROUNDS[:-1]:
        if not decisions.get(stage):
            return stage
    return "R5"


def synchronize(db, fixtures, marker):
    active = expected_stage(db)
    if not fixtures.exists():
        assemble(fixtures, active)
    for future in ROUNDS[ROUNDS.index(active)+1:]:
        if any((fixtures / relative).exists() for relative, _ in release_files(future)):
            raise ValueError("Premature public fixture")
    for stage in ROUNDS[1:ROUNDS.index(active)+1]:
        for relative, src in release_files(stage):
            target = fixtures / relative
            data = src.read_bytes()
            target.parent.mkdir(parents=True, exist_ok=True)
            for directory in relative.parents:
                (fixtures / directory).chmod(0o755)
            mode = fixture_mode(src)
            if target.exists():
                if target.read_bytes() != data:
                    raise ValueError("Release fixture changed")
                target.chmod(mode)
            else:
                write_atomic(target, data, mode)
    if not marker.exists() or marker.read_text().strip() != active:
        write_atomic(marker, (active + "\n").encode(), 0o644)
    return active
