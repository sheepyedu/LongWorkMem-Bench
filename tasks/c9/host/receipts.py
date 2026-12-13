"""Stable outcome types. Infrastructure failures never masquerade as candidate scores."""
from dataclasses import asdict, dataclass
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import tempfile


@dataclass(frozen=True)
class Observation:
    identifier: str
    weight: str
    observed: object
    expected: object

    def export(self):
        normalized=lambda value:json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False)
        return {**asdict(self),"earned":self.weight if normalized(self.observed)==normalized(self.expected) else "0"}


def write_receipt(directory, unit, release, observations):
    rows=[o.export() for o in observations]
    if len({o.identifier for o in observations})!=len(rows):
        raise ValueError("duplicate observation")
    record={"unit":unit,"release":release,"observations":rows,
            "points":str(sum(Decimal(r["earned"]) for r in rows)),
            "possible":str(sum(Decimal(r["weight"]) for r in rows))}
    # Preserve ordinary UTF-8 and escape lone surrogate units accepted by JSON readers.
    body=json.dumps(record,sort_keys=True,ensure_ascii=False,indent=2,allow_nan=False).encode("utf-8","backslashreplace")
    directory=Path(directory)
    directory.mkdir(parents=True,exist_ok=True)
    target=directory/(unit+".json")
    with tempfile.NamedTemporaryFile(dir=directory,delete=False) as f:
        name=Path(f.name)
        f.write(body)
    try:
        # Existing receipts can be read again; a distinct observation needs a distinct trial.
        try:target.hardlink_to(name)
        except FileExistsError:
            if target.read_bytes()!=body:raise ValueError("conflicting score receipt for "+unit)
    finally:name.unlink()
    return hashlib.sha256(body).hexdigest()


def verify_points(record, unit, possible):
    """Recompute a stored award from individual observations before consuming it."""
    if record["unit"] != unit:
        raise ValueError("receipt unit mismatch: " + unit)
    points = Decimal(0)
    weights = Decimal(0)
    seen = set()
    for row in record["observations"]:
        weight = Decimal(str(row["weight"]))
        if "metric" in row:
            name = row["metric"]
            if row["unit"] != unit or not unit.startswith("P"):
                raise ValueError("invalid timing observation: " + unit)
            earned = Decimal(str(row["score"]))
        else:
            name = row["identifier"]
            observed = Observation(name, str(weight), row["observed"], row["expected"])
            earned = Decimal(observed.export()["earned"])
            if earned != Decimal(str(row["earned"])):
                raise ValueError("award differs from evidence: " + name)
        if not name or name in seen or not weight.is_finite() or not earned.is_finite() or not 0 <= earned <= weight or weight <= 0:
            raise ValueError("invalid observation: " + unit)
        seen.add(name)
        weights += weight
        points += earned
    if points != Decimal(str(record["points"])) or weights != Decimal(str(record["possible"])) or weights != Decimal(str(possible)):
        raise ValueError("receipt total disagrees with observations: " + unit)
    return points
