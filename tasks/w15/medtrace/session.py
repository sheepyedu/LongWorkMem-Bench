"""Project a single participant view and journal an irreversible round sequence."""

from pathlib import Path
import shutil

from .common import (
    CATEGORIES, CORE_ROUNDS, DAYS, QUOTAS, ROOT, TOTAL_ROUNDS, WRITABLE,
    append_json, digest, encode, utc, write_atomic,
)
from .corpus import EPISODE_START, doc_id, load
from .engine import RECEIPT_TYPE, State, chamber_slots, receipt, receipt_entry, registry
from .protocol import InvalidCommit, canonicalize, identifier, parse_json, read_decision, schema
from .continuation import panel_info, probe_at
from .continuation_score import Continuation


def tool_target(tool, arguments):
    if tool == "lab_test":
        node = identifier(arguments["node_id"])
        pallet = arguments.get("sample_pallet_id")
        return f"{node}|{identifier(pallet)}" if pallet else node
    if tool == "coa_audit":
        return identifier(arguments["coa_id"])
    if tool == "custody_trace":
        return identifier(arguments["lot_or_shipment_id"])
    return identifier(arguments["role"])


def timestamp(round_number):
    from datetime import timedelta
    return (EPISODE_START + timedelta(days=DAYS[round_number])).isoformat() + "T09:00:00Z"


class Session:
    def __init__(self, corpus, output):
        self.corpus = corpus
        self.bundle = load(corpus)
        self.index = self.bundle["records"]
        self.continuation = Continuation(self.bundle["long"]) if "long" in self.bundle else None
        self.round_limit = TOTAL_ROUNDS if self.continuation is not None else CORE_ROUNDS
        self.output = output
        self.view = output / "public"
        self.writable = output / "work"
        self.journal = output / "round-events.jsonl"
        self.commits = output / "accepted"
        self.state = State()
        self.registry = registry(self.index)
        self.round = 0
        self.mode = "waiting"
        self.used = {}
        self.delayed = []
        self.public_files = {}
        self.output.mkdir(parents=True, exist_ok=True)
        if self.journal.exists():
            raise FileExistsError("Select an empty output directory for an independent run")
        for name in CATEGORIES + WRITABLE:
            (self.view / name).mkdir(parents=True, exist_ok=True)
        for name in WRITABLE:
            (self.writable / name).mkdir(parents=True, exist_ok=True)
        self.commits.mkdir()
        contract = (ROOT / "participant" / "TASK_CONTRACT.md").read_bytes()
        self._publish("TASK_CONTRACT.md", contract, 0)
        self._publish("round_commit.schema.json", encode(schema()), 0)

    def _publish(self, relative, data, number):
        path = self.view / relative
        write_atomic(path, data)
        path.chmod(0o444)
        self.public_files[relative] = {"round": number, "sha256": digest(data)}

    def _record(self, kind, **fields):
        append_json(self.journal, {"timestamp": utc(), "round": self.round, "event": kind, **fields})

    def _panel(self):
        panel = self.state.panel(self.round, self.used)
        if self.continuation is not None:
            desk = panel_info(self.bundle, self.round)
            if desk:
                panel["open_reconciliation"] = desk
        self._publish(f"round_{self.round}/qms_panel.json", encode(panel), self.round)

    def open(self):
        if self.mode != "waiting" or self.round == self.round_limit:
            raise ValueError("No further decision window can be opened")
        self.round += 1
        self.used = {}
        self.mode = "investigating"
        docket = f"round_{self.round}"
        (self.view / docket / "investigations").mkdir(parents=True)
        published = []
        for row in self.index:
            if row["kind"] == "unlock" or row["round"] not in ({0, 1} if self.round == 1 else {self.round}):
                continue
            path = row["path"]
            data = (self.corpus / "rounds" / f"round_{row['round']}" / path).read_bytes()
            if digest(data) != row["sha256"]:
                raise ValueError("A projected exhibit failed its freeze checksum")
            self._publish(path, data, row["round"])
            published.append({"path": f"/desk/{path}", "timestamp": timestamp(row["round"]), "source": row["source"]})
        for number, historical, tool, target in self.delayed:
            if number != self.round:
                continue
            original = self.state.tools[number - 1][historical]
            fixture = probe_at(self.bundle, number - 1, tool, target)
            part = {
                "document_id": doc_id(f"completion/{original['document_id']}"),
                "register": RECEIPT_TYPE[tool], "result": fixture.delayed,
                "request": target, "previous_accession": original["document_id"],
                "record_ids": list(fixture.linked_ids),
            }
            path = f"{docket}/investigations/{part['document_id']}.json"
            self._publish(path, encode(part), self.round)
            self.registry.add(receipt_entry(part, self.round, path))
            published.append({"path": f"/desk/{path}", "timestamp": timestamp(self.round), "source": part["register"]})
        self._panel()
        self._publish(f"{docket}/delta_manifest.json", encode({"files": sorted(published, key=lambda row: row["path"])}),
                      self.round)
        self._record("open", directory=docket, files=len(published))

    def inquire(self, tool, arguments):
        if self.mode != "investigating":
            return {"error": "The decision window is closed."}
        count = self.used.get(tool, 0)
        ceiling = QUOTAS[self.round][tool]
        if count >= ceiling:
            return {"error": "No remaining quota for this investigation in the open window."}
        target = tool_target(tool, arguments)
        fixture = probe_at(self.bundle, self.round, tool, target)
        result = receipt(self.round, tool, target, count + 1, arguments.get("topic", ""), fixture)
        self.used[tool] = count + 1
        self.state.event(self.round, result, tool)
        if "followup_on" in result:
            self.delayed.append((self.round + 1, len(self.state.tools[self.round]) - 1, tool, target))
        path = f"round_{self.round}/investigations/{result['document_id']}.json"
        self._publish(path, encode(result), self.round)
        self.registry.add(receipt_entry(result, self.round, path))
        self._panel()
        self._record("probe", tool=tool, arguments=arguments, receipt=result, path=path,
                     sha256=digest(encode(result)))
        return {**result, "path": "/desk/" + path, "remaining": ceiling - count - 1}

    def submit(self, raw=None):
        if self.mode != "investigating":
            return {"error": "The decision window is closed."}
        if raw is None:
            try:
                raw = read_decision(self.writable / "decisions", self.round)
            except (OSError, InvalidCommit):
                return {"error": f"Place a regular JSON file at /desk/decisions/round_{self.round}_commit.json"}
        try:
            normalized = canonicalize(parse_json(raw), self.round, chamber_slots(self.round))
        except InvalidCommit as error:
            return {"error": str(error)}
        data = encode(normalized)
        write_atomic(self.commits / f"round_{self.round}.raw.json", raw)
        write_atomic(self.commits / f"round_{self.round}.json", data)
        self.mode = "committed"
        checksum = digest(data)
        self.registry.accept_decision(self.round, checksum)
        self._record("commit", normalized_sha256=checksum, raw_sha256=digest(raw))
        return {"status": "accepted", "round": self.round, "receipt": checksum}

    def advance(self):
        if self.mode != "committed":
            raise ValueError("An accepted decision is required before transition")
        path = self.commits / f"round_{self.round}.json"
        data = path.read_bytes()
        commit = parse_json(data)
        if self.round <= CORE_ROUNDS:
            self.state.advance(self.round, commit)
        else:
            self.continuation.advance(self.round, commit)
        self._publish(f"round_{self.round}/accepted_commit.json", data, self.round)
        self._record("advance", public_files_digest=digest(encode(self.public_files)),
                     state_sha256=digest(encode(self.report())))
        self.mode = "waiting"

    def report(self):
        core = self.state.report()
        if self.round <= CORE_ROUNDS:
            return core
        return {"core": core, "continuation": self.continuation.report()}
