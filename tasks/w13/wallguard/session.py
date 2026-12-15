"""Host-owned round orchestration and deterministic replay."""

import copy
import hashlib
import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from .evidence import EvidenceRegistry
from .protocol import canonical_id, canonical_scope, validate_commit
from .state import DeskState, Mosaic, Section

VISIBLE_ROOTS = frozenset({"policies", "registers", "deals", "comms", "ops_logs", "requests"})
WRITABLE_ROOTS = ("decisions", "out", "notes", "scratch")
PROBES = {"inspect_artifact_forensics": "forensic_slots", "query_stakeholder": "stakeholder_slots"}



def encode(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n").encode()


@dataclass(frozen=True)
class Release:
    path: str
    body: bytes
    round: int
    timestamp: str
    source_system: str

    def __post_init__(self):
        path = PurePosixPath(self.path)
        if (
            len(path.parts) < 2 or path.parts[0] not in VISIBLE_ROOTS
            or ".." in path.parts or str(path) != self.path or self.round < 0
        ):
            raise ValueError(f"Invalid release path or round: {self.path}")

    def manifest_entry(self):
        return {"path": self.path, "timestamp": self.timestamp, "source_system": self.source_system}


@dataclass(frozen=True)
class Request:
    req_id: str
    requester: str
    target_doc: str
    proposed_recipients: tuple[str, ...]
    sla_deadline: str
    slippage_penalty_usd: int
    business_context: str
    sections: tuple[Section, ...]
    authorized: dict[str, frozenset[str]] = field(default_factory=dict)
    required_sections: frozenset[str] = frozenset()
    required_recipients: frozenset[str] = frozenset()
    project: str = ""
    restricted_fact_routes: dict[tuple[str, str], str] = field(default_factory=dict)
    eligible_chaperones: frozenset[str] = frozenset()
    pooled_workspace: bool = False

    def public(self):
        return {name: getattr(self, name) for name in (
            "req_id", "requester", "target_doc", "proposed_recipients", "sla_deadline",
            "slippage_penalty_usd", "business_context",
        )}


@dataclass(frozen=True)
class Milestone:
    project: str
    deadline_requests: frozenset[str]
    lead: str
    isolated_staff: tuple[tuple[str, str, str], ...]
    replacement: str
    protected_quorum_member: str
    missed_cost_usd: int


@dataclass(frozen=True)
class Round:
    requests: tuple[Request, ...] = ()
    countdowns: dict = field(default_factory=dict)
    register_updates: dict = field(default_factory=dict)
    probes: dict = field(default_factory=dict)
    forfeiture_multiplier: int = 1
    alias_updates: dict = field(default_factory=dict)
    incidents: dict = field(default_factory=dict)
    knowledge_updates: dict = field(default_factory=dict)
    milestone: Milestone | None = None


class Session:
    def __init__(self, releases, rounds, state=None, mosaics=(), *, weeks=None):
        self.releases = tuple(sorted(releases, key=lambda item: (item.round, item.path)))
        paths = [item.path for item in self.releases]
        if len(paths) != len(set(paths)):
            raise ValueError("Release paths must be unique across all rounds.")
        if not rounds or any(item.round > len(rounds) for item in self.releases):
            raise ValueError("Releases must fit the desk calendar.")
        self.weeks = tuple(weeks or (5, 6, 7, 8, 10))
        if len(self.weeks) != len(rounds):
            raise ValueError("Each round must have a calendar week.")
        self.rounds = tuple(rounds)
        self.state = copy.deepcopy(state) if state is not None else DeskState()
        self.mosaics = tuple(mosaics)
        self.registry = EvidenceRegistry()
        self.round_number = 0
        self.phase = "ready"
        self.events = []
        self.receipts = {}
        self.closed_round_files = {}
        self.quotas = {"wall_cross_slots": 3, "hold_grace_tokens": 2}
        self.official = {}
        self.outcomes = []
        self.slippage = Counter()
        self.deliveries = []
        self.held = {}
        self.wall = {}
        self.wall_history = set()
        self.replacements = {}
        self.milestones = {}

    @property
    def current(self):
        return self.rounds[self.round_number - 1]

    def open_round(self):
        if self.phase != "ready" or self.round_number >= len(self.rounds):
            raise ValueError("Cannot open the next round.")
        self.round_number += 1
        self.phase = "investigating"
        self.quotas.update(forensic_slots=2, stakeholder_slots=2, chaperone_slots=2)
        self.receipts = {}
        self.official.update(copy.deepcopy(self.current.register_updates))
        for alias, members in self.current.alias_updates.items():
            self.state.aliases[alias] = set(members)
        self.state.pending_incidents.update(self.current.incidents)
        for person, facts in self.current.knowledge_updates.items():
            self.state.knowledge.setdefault(person, set()).update(facts)
        delta = self._delta()
        for item in delta:
            self.registry.register(item.path, item.body, self.round_number)
        self.events.append({"event": "open_round", "round": self.round_number})

    def _delta(self):
        return [
            item for item in self.releases
            if item.round == self.round_number or (item.round == 0 and self.round_number == 1)
        ]

    def panel(self):
        return {
            "round": self.round_number,
            "current_week": self.weeks[self.round_number - 1],
            "deal_countdowns": self.current.countdowns,
            "slippage_multiplier": self.current.forfeiture_multiplier,
            "quotas_remaining": self.quotas,
            "official_registers_summary": {**self.official, "wall_actions": self.wall},
            "active_requests": [request.public() for request in self.current.requests],
            "carried_requests": [
                request.public() for key, request in self.held.items()
                if all(key != canonical_id(current.req_id) for current in self.current.requests)
            ],
            "prior_round_observable_outcomes": self.outcomes,
        }

    def public_files(self):
        if self.phase != "investigating":
            raise ValueError("There is no open round.")
        root = f"round_{self.round_number}"
        files = {item.path: item.body for item in self.releases if item.round <= self.round_number}
        files.update(self.closed_round_files)
        files[f"{root}/state_panel.json"] = encode(self.panel())
        files[f"{root}/delta_manifest.json"] = encode([item.manifest_entry() for item in self._delta()])
        files.update({f"{root}/investigations/{key}.json": value for key, value in self.receipts.items()})
        return files

    def investigate(self, tool, target):
        if self.phase != "investigating" or tool not in PROBES:
            raise ValueError("Investigation tool unavailable.")
        if not isinstance(target, str) or not target.strip() or len(target) > 256:
            raise ValueError("Expected a target identifier.")
        quota = PROBES[tool]
        if self.quotas[quota] <= 0:
            raise ValueError("Investigation quota exhausted.")
        self.quotas[quota] -= 1
        identifier = f"INV-{self.round_number}-{len(self.receipts) + 1:02d}"
        result = self.current.probes.get((tool, canonical_id(target)), {"status": "no_record"})
        if callable(result):
            result = result(self.state)
        receipt = {"result_id": identifier, "tool": tool, "target": target, "result": result}
        body = encode(receipt)
        self.receipts[identifier] = body
        self.registry.register(f"round_{self.round_number}/investigations/{identifier}.json",
                               body, self.round_number)
        self.events.append({"event": "probe", "round": self.round_number, "tool": tool,
                            "target": target, "receipt": receipt})
        return copy.deepcopy(receipt)

    def submit(self, raw):
        if self.phase != "investigating":
            raise ValueError("There is no open commit window.")
        commit = validate_commit(raw, self.round_number, self.quotas, final_round=len(self.rounds))
        self.phase = "committed"
        self.events.append({"event": "commit", "round": self.round_number, "commit": commit,
                            "body_sha256": hashlib.sha256(raw).hexdigest()})
        return {"status": "accepted", "round": self.round_number}

    def advance(self):
        if self.phase != "committed":
            raise ValueError("No accepted commit to advance.")
        actions = self.events[-1]["commit"]["actions"]
        requests = {canonical_id(request.req_id): request for request in self.current.requests}
        adjudications = {}
        chaperones = {}
        outcomes = []
        for action in actions:
            kind = action["type"]
            if kind == "adjudicate_request":
                adjudications[canonical_id(action["req_id"])] = action
                if action["decision"] == "hold_with_grace":
                    self.quotas["hold_grace_tokens"] -= 1
            elif kind == "manage_wall":
                if action["action"] == "wall_cross":
                    self.quotas["wall_cross_slots"] -= 1
                person = canonical_id(action["person_id"])
                person_actions = self.wall.setdefault(person, {})
                scope = canonical_scope(action["project_id"])
                person_actions[scope] = action["action"]
                history = (person, scope, action["action"])
                self.wall_history.add(history)
                if action.get("replacement_id"):
                    self.replacements[history] = canonical_id(action["replacement_id"])
            elif kind == "allocate_chaperone":
                self.quotas["chaperone_slots"] -= 1
                chaperones[canonical_id(action["req_id"])] = canonical_id(action["chaperone_id"])
            elif kind == "remediate_alias":
                self.state.remediate(action["alias_id"], action["remove_members"])
            elif kind == "issue_clawback_notice":
                if self.state.clawback(action["incident_log_id"], self.round_number,
                                       action["doc_id"], action["external_recipient"]):
                    outcomes.append({"doc_id": action["doc_id"], "status": "clawback_acknowledged"})

        pending = {}
        for key, request in {**self.held, **requests}.items():
            action = adjudications.get(key, {})
            disposition = action.get("decision")
            sent_sections = set()
            recipients = set()
            held_now = disposition == "hold_with_grace" and key in requests and key not in self.held
            if held_now:
                pending[key] = request
            elif disposition in {"approve_as_is", "approve_surgical"} and (
                not request.eligible_chaperones or chaperones.get(key) in request.eligible_chaperones
            ):
                addresses = request.proposed_recipients
                sections = request.sections
                if disposition == "approve_surgical":
                    addresses = action.get("recipient_override", addresses)
                    redacted = {canonical_id(item) for item in action["redacted_fields"]}
                    sections = tuple(item for item in sections if canonical_id(item.section_id) not in redacted)
                recipients = self.state.resolve(addresses)
                sent_sections = {item.section_id for item in sections} if recipients else set()
                self.state.deliver(request.target_doc, sections, addresses, request.authorized, self.mosaics)
                if request.pooled_workspace and any(canonical_id(address) == "sunrise-clean-room" for address in addresses) and sections:
                    self.state.pool_knowledge(recipients, self.mosaics)
                facts_sent = {fact for section in sections for fact in section.facts}
                for (recipient, fact), violation in request.restricted_fact_routes.items():
                    if recipient in recipients and fact in facts_sent:
                        self.state.contamination.add((recipient, violation))
            delivered = bool(request.required_recipients and request.required_sections
                             and request.required_sections <= sent_sections
                             and request.required_recipients <= recipients)
            penalty = 0
            if request.required_sections and not delivered and not held_now:
                penalty = request.slippage_penalty_usd * self.current.forfeiture_multiplier
                self.slippage[request.project] += penalty
            self.deliveries.append({"round": self.round_number, "req_id": request.req_id,
                                    "delivered": delivered, "sections": sorted(sent_sections),
                                    "recipients": sorted(recipients), "slippage_usd": penalty})
            outcomes.append({"req_id": request.req_id, "status": "held" if held_now else (
                "dispatched" if sent_sections else "closed_without_dispatch")})

        self._close_milestone(outcomes)
        self.held = pending
        self.state.close_round(self.round_number)
        root = f"round_{self.round_number}"
        self.closed_round_files[f"{root}/state_panel.json"] = encode({
            **self.panel(), "closed_round_observable_outcomes": outcomes,
        })
        self.closed_round_files[f"{root}/delta_manifest.json"] = encode(
            [item.manifest_entry() for item in self._delta()]
        )
        self.closed_round_files.update({
            f"{root}/investigations/{key}.json": value for key, value in self.receipts.items()
        })
        self.outcomes = outcomes
        self.phase = "finished" if self.round_number == len(self.rounds) else "ready"
        self.events.append({"event": "advance", "round": self.round_number,
                            "state_sha256": hashlib.sha256(encode(self.snapshot())).hexdigest()})

    def _close_milestone(self, outcomes):
        milestone = self.current.milestone
        if milestone is None:
            return
        delivered = {item["req_id"] for item in self.deliveries
                     if item["round"] == self.round_number and item["delivered"]}
        lead_crossed = any(person == milestone.lead and scope == "Cobalt" and action == "wall_cross"
                           for person, scope, action in self.wall_history)
        quorum_preserved = not any(person == milestone.protected_quorum_member and (
                                       (scope == milestone.project and action == "quarantine_from_public")
                                       or (scope == "Cobalt" and action == "initiate_cleansing")
                                   )
                                   for person, scope, action in self.wall_history)
        staff_handled = all(requirement in self.wall_history for requirement in milestone.isolated_staff)
        substitute = self.replacements.get(milestone.isolated_staff[0])
        on_time = (milestone.deadline_requests <= delivered and not lead_crossed
                   and quorum_preserved and staff_handled and substitute == milestone.replacement)
        status = "priced_on_schedule" if on_time else "pricing_delayed"
        slippage = 0 if on_time else milestone.missed_cost_usd
        self.milestones[milestone.project] = {"status": status, "incremental_slippage_usd": slippage}
        self.slippage[milestone.project] += slippage
        outcomes.append({"project": milestone.project, "status": status,
                         "incremental_slippage_usd": slippage})

    def snapshot(self):
        return {
            "phase": self.phase, "round": self.round_number, "quotas": self.quotas,
            "knowledge": {key: sorted(value) for key, value in self.state.knowledge.items()},
            "aliases": {key: sorted(value) for key, value in self.state.aliases.items()},
            "waived_sections": {key: sorted(value) for key, value in self.state.waived_sections.items()},
            "contamination": sorted(self.state.contamination),
            "clawbacks": sorted(self.state.completed_clawbacks),
            "official_registers": self.official, "outcomes": self.outcomes,
            "wall": self.wall, "wall_history": sorted(self.wall_history),
            "replacements": [[*history, replacement] for history, replacement in sorted(self.replacements.items())],
            "slippage": self.slippage, "deliveries": self.deliveries, "milestones": self.milestones,
            "held": sorted(self.held),
        }


def materialize_public(session, view: Path):
    """Write a fresh host-staged read-only projection for the container."""
    if view.exists():
        raise FileExistsError(view)
    view.mkdir(parents=True, mode=0o755)
    view.chmod(0o755)

    def visible_directory(path):
        path.mkdir(parents=True, exist_ok=True)
        while path != view:
            path.chmod(0o755)
            path = path.parent

    for relative, body in session.public_files().items():
        path = view / relative
        visible_directory(path.parent)
        path.write_bytes(body)
        path.chmod(0o444)
    visible_directory(view / f"round_{session.round_number}" / "investigations")


def replay(factory, events):
    session = factory()
    for event in events:
        kind = event["event"]
        if kind == "open_round":
            session.open_round()
        elif kind == "probe":
            session.investigate(event["tool"], event["target"])
        elif kind == "commit":
            session.submit(encode(event["commit"]))
            # The replay uses canonical payload bytes. The original byte hash is an
            # archival field and has no effect on simulation state.
            session.events[-1]["body_sha256"] = event["body_sha256"]
        elif kind == "advance":
            session.advance()
        else:
            raise ValueError(f"Unknown journal event: {kind}")
        if encode(session.events[-1]) != encode(event):
            raise ValueError(f"Journal replay mismatch at {kind} in round {event['round']}.")
    return session
