"""Read completed C12 rounds from a native session's intake database."""

from contextlib import closing
from pathlib import Path
import sqlite3


def completed_rounds(intake_db: str | Path) -> int | None:
    """Count distinct rounds with valid round snapshots, or return unknown."""
    try:
        uri = Path(intake_db).resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=0.1)) as db:
            count, = db.execute(
                "SELECT COUNT(DISTINCT stage) FROM snapshots "
                "WHERE phase='round' AND manifest_valid=1 "
                "AND stage IN ('R1', 'R2', 'R3', 'R4', 'R5')"
            ).fetchone()
        return count
    except (OSError, sqlite3.Error):
        return None
