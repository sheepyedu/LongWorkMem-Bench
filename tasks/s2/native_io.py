"""Host-only native runner paths and journal helpers."""
from datetime import datetime, timezone
import os
from pathlib import Path

from .scenario import wire

ROOT = Path(__file__).resolve().parent
BUILD = Path(os.environ.get("FAB_NATIVE_ASSETS", "/root/fab-s2-data/native-assets")).resolve()


def now():
    return datetime.now(timezone.utc).isoformat()


def write_jsonl(path, event):
    with path.open("ab") as handle:
        handle.write(wire(event) + b"\n")
