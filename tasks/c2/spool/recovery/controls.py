"""Reference for the two explicitly named backup failure boundaries."""

import sys
from pathlib import Path
from ..controls import drive
from . import runner
from .grade import score


def harden(work):
    p = work / "project/feedkit/checkpoint.py"
    src = p.read_text().replace(
        "def save(path, office, spool):", "def _save(path, office, spool):"
    )
    src = src.replace(
        "def load(path, office, spool):",
        """def save(path, office, spool):
    import os
    dest=Path(path)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        new=Path(tmp)/"complete.pack"
        _save(new,office,spool)
        os.replace(new,dest)

def load(path, office, spool):
    # Preflight both configured targets before either live image is replaced.
    for dest in (office,spool):
        with closing(sqlite3.connect(dest)) as db:
            db.execute("pragma schema_version").fetchone()
""",
    )
    p.write_text(src)


if __name__ == "__main__":
    drive(Path(sys.argv[1]), runner=runner, extra_repair=harden, grader=score)
