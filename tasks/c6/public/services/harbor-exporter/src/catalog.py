"""Portable catalog interface shipped alongside the deployed CSV command."""
from dataclasses import dataclass
import json

@dataclass(frozen=True)
class Entry:
    key: str
    value: str
    at: str
    format: str

def load(backup):
    entries=json.loads((backup/"catalog.json").read_bytes())["entries"]
    return [Entry(**{f:row[f] for f in Entry.__dataclass_fields__}) for row in entries]

def visible_keys(backup):
    return sorted(row.key for row in load(backup))
