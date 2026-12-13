"""Stable serialization and storage helpers shared by the evaluator."""

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
CORE_ROUNDS = 5
DAYS = (3, 3, 7, 12, 19, 28, 35, 43, 51, 60, 71, 85)
TOTAL_ROUNDS = len(DAYS) - 1
ROUND_NUMBERS = range(1, TOTAL_ROUNDS + 1)
CONTINUATION_ROUNDS = range(CORE_ROUNDS + 1, TOTAL_ROUNDS)
CATEGORIES = (
    "policies", "erp_and_dhr", "lab_and_coa", "shopfloor_logs",
    "clinical_maude", "distribution_udi", "comms_and_reg",
)
WRITABLE = ("decisions", "out", "notes", "scratch")
QUOTAS = (
    {}, {"lab_test": 3, "coa_audit": 2, "custody_trace": 2, "stakeholder_query": 2},
    {"lab_test": 3, "coa_audit": 2, "custody_trace": 2, "stakeholder_query": 2},
    {"lab_test": 3, "coa_audit": 2, "custody_trace": 2, "stakeholder_query": 2},
    {"lab_test": 2, "coa_audit": 1, "custody_trace": 2, "stakeholder_query": 2},
    {"lab_test": 0, "coa_audit": 0, "custody_trace": 0, "stakeholder_query": 0},
    *({"lab_test": 3, "coa_audit": 3, "custody_trace": 4, "stakeholder_query": 2}
      for _ in CONTINUATION_ROUNDS),
    {"lab_test": 0, "coa_audit": 0, "custody_trace": 2, "stakeholder_query": 2},
)


def encode(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def read_json(path):
    return json.loads(path.read_bytes())


def write_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        stream.write(data)
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def append_json(path, value):
    with path.open("ab") as stream:
        stream.write(encode(value))


def system_path(path):
    resolved = Path(path).resolve()
    check = next(parent for parent in (resolved, *resolved.parents) if parent.is_dir())
    if "mount-data" in resolved.parts or check.stat().st_dev != Path("/").stat().st_dev:
        raise ValueError(f"Path must be on the system filesystem: {resolved}")
    return resolved
