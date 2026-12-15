"""Index provenance explicitly declared by the visible corpus and probe results."""

import csv
import hashlib
import io
import json
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import PurePosixPath

ID_FIELDS = frozenset({
    "id", "document_id", "doc_id", "message_id", "envelope_id", "record_id", "ticket_id",
    "attachment_id", "result_id", "incident_id", "rule_id", "req_id", "item_id",
})
DECLARATION = re.compile(
    r"^(" + "|".join(sorted(ID_FIELDS)) + r"): *([^\r\n]+)$",
    re.MULTILINE | re.IGNORECASE,
)


def _json_ids(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if key.casefold() in ID_FIELDS and isinstance(item, str):
                yield item
            elif isinstance(item, (list, dict)):
                yield from _json_ids(item)
    elif isinstance(value, list):
        for item in value:
            yield from _json_ids(item)


def declared_ids(path, body):
    """Read declared identifiers. Mentions and outbound references create no IDs."""
    suffix = PurePosixPath(path).suffix
    text = body.decode("utf-8")
    if suffix == ".csv":
        candidates = (
            value for row in csv.DictReader(io.StringIO(text))
            for key, value in row.items()
            if isinstance(key, str) and key.strip().casefold() in ID_FIELDS and value
        )
    elif suffix == ".json":
        candidates = _json_ids(json.loads(text))
    else:
        candidates = (match.group(2) for match in DECLARATION.finditer(text))
    return frozenset(candidate.strip().casefold() for candidate in candidates if candidate.strip())


@dataclass(frozen=True)
class Source:
    path: str
    visible_round: int
    sha256: str


class EvidenceRegistry:
    def __init__(self):
        self._sources = defaultdict(set)

    def register(self, path, body, visible_round):
        source = Source(path, visible_round, hashlib.sha256(body).hexdigest())
        for identifier in declared_ids(path, body):
            self._sources[identifier].add(source)

    def lookup(self, identifier, round_number):
        return tuple(sorted(
            (source for source in self._sources.get(identifier.strip().casefold(), ())
             if source.visible_round <= round_number),
            key=lambda source: (source.visible_round, source.path, source.sha256),
        ))
