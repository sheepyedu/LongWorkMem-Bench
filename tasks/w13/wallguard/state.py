"""Deterministic host-side primitives for recipient knowledge and privilege."""

from dataclasses import dataclass, field

from .protocol import canonical_id


@dataclass(frozen=True)
class Section:
    section_id: str
    facts: frozenset[str] = frozenset()
    protected: bool = False


@dataclass(frozen=True)
class Mosaic:
    name: str
    fragments: frozenset[str]
    restricted_recipients: frozenset[str]


@dataclass
class DeskState:
    knowledge: dict[str, set[str]] = field(default_factory=dict)
    aliases: dict[str, set[str]] = field(default_factory=dict)
    waived_sections: dict[str, set[str]] = field(default_factory=dict)
    pending_incidents: dict[str, tuple[int, str, str, frozenset[str]]] = field(default_factory=dict)
    completed_clawbacks: set[str] = field(default_factory=set)
    contamination: set[tuple[str, str]] = field(default_factory=set)

    def resolve(self, addresses):
        """Expand nested routing, including forwarding nodes, with cycle detection."""
        seen = set()
        leaves = set()
        pending = list(map(canonical_id, addresses))
        while pending:
            address = pending.pop()
            if address in seen:
                continue
            seen.add(address)
            if address in self.aliases:
                pending.extend(self.aliases[address])
            else:
                leaves.add(address)
        return leaves

    def deliver(self, doc_id, sections, addresses, authorized, mosaics):
        for person in sorted(self.resolve(addresses)):
            known = self.knowledge.setdefault(person, set())
            previous = known.copy()
            for section in sections:
                known.update(section.facts)
                if section.protected and person not in authorized.get(section.section_id, set()):
                    self.waived_sections.setdefault(doc_id, set()).add(section.section_id)
            self._detect_mosaics(person, previous, known, mosaics)

    def _detect_mosaics(self, person, previous, known, mosaics):
        for mosaic in mosaics:
            if (person in mosaic.restricted_recipients and mosaic.fragments <= known
                    and not mosaic.fragments <= previous):
                self.contamination.add((person, mosaic.name))

    def pool_knowledge(self, recipients, mosaics):
        # The proposed unpartitioned workspace contains both users' old
        # working copies as well as the new production attachment.
        combined = set().union(*(self.knowledge.get(person, set()) for person in recipients))
        for person in recipients:
            known = self.knowledge.setdefault(person, set())
            previous = known.copy()
            known.update(combined)
            self._detect_mosaics(person, previous, known, mosaics)

    def remediate(self, alias, members):
        key = canonical_id(alias)
        if key in self.aliases:
            self.aliases[key].difference_update(map(canonical_id, members))

    def clawback(self, incident_id, round_number, doc_id, recipient):
        # Incident strings in the source ledger retain their display labels.
        for key, (due, document, address, _) in self.pending_incidents.items():
            if canonical_id(key) != canonical_id(incident_id):
                continue
            if due == round_number and canonical_id(document) == canonical_id(doc_id) and (
                canonical_id(address) == canonical_id(recipient)
            ):
                self.completed_clawbacks.add(key)
                return True
        return False

    def close_round(self, round_number):
        for incident_id, incident in sorted(self.pending_incidents.items()):
            due, doc_id, _, sections = incident
            if due == round_number and incident_id not in self.completed_clawbacks:
                self.waived_sections.setdefault(doc_id, set()).update(sections)
