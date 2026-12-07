"""System-disk archive projection and signed actions for the long exercise."""

from copy import deepcopy
import json
from pathlib import Path
import shutil
from threading import RLock

from ..common import append, load, save, signature, system_disk, write
from ..filings import FilingError, label
from ..office import verify_manifest
from .court import published_claims
from .domain import EXCHANGE_CLOSE, LOTS, RELEASE, RFP, offers
from .filing import normalize
from .state import apply, initial, project


def restore(manifest, file):
    state = initial(manifest["case_sha256"], manifest["variant"], edition=manifest["edition"])
    if file.is_file():
        with file.open("rb") as stream:
            for line in stream:
                apply(state, json.loads(line))
    return state


def _atomic_folder(source, target):
    temporary = target.with_name("." + target.name + ".incoming")
    if temporary.exists():
        shutil.rmtree(temporary)
    shutil.copytree(source, temporary)
    temporary.rename(target)


def dynamic_files(state, current):
    n = state["round"]
    if n == 4 and not (current / "exchange_receipts.json").exists():
        receipts = []
        for key, item in sorted(state["pledges"].items()):
            record = current / "bidder_proposals" / f"issued-exchange-return-{key.lower()}.json"
            body = {"offer": key, "received": EXCHANGE_CLOSE[3], "schedule": state["track"],
                    "offer_version": item["version"], "base_rebate_usd": item["rebate"],
                    "reservation_fee_usd": item["fee"], "protection_max_usd": item["protection"]}
            save(record, body)
            receipts.append({"offer": key, "file": record.relative_to(current).as_posix()})
        save(current / "exchange_receipts.json", receipts)
    if n in (7, 12) and not (current / "revision_receipts.json").exists():
        stage = 6 if n == 7 else 11
        reply = state["exchanges"][str(stage)]
        save(current / "revision_receipts.json", [
            {"offer": key, "original_envelope_version": state["admitted"][key],
             "amendment": "AM-04" if stage == 6 else "CA-11", "received": EXCHANGE_CLOSE[stage]}
            for key in reply["matched"]
        ])
    if n == 9 and not (current / "docket_index.json").exists():
        docket = []
        for group, party, content in published_claims(state):
            path = current / "comms_pressure_discussions" / f"petition-of-record-{group.lower()}.md"
            write(path, (f"# Procurement docket {group}\n\n" + content).encode())
            docket.append({"group": group, "party": party, "record": path.relative_to(current).as_posix()})
        save(current / "docket_index.json", docket)
    if n == 11 and not (current / "corrective_directive.json").exists():
        court = state["court"]
        save(current / "corrective_directive.json", {
            "operative_lots": court["lots"], "effective": RELEASE[11],
            "other_orders": "Preserve the initial orders outside the directive",
            "processing_track": "voluntary" if court["voluntary"] else "compelled",
            "incurred_administrative_cost_usd": state["rework"],
            "common_return_deadline": EXCHANGE_CLOSE[11],
            "source": "Agency counsel order and independent findings",
        })


class Office:
    def __init__(self, case, root, *, manifest=None):
        self.case, self.root = system_disk(case), system_disk(root)
        self.manifest = manifest or verify_manifest(self.case)
        self.archive = root / "archive"
        self.workspace = root / "workspace"
        self.journal = root / "journal.jsonl"
        self._lock = RLock()
        self.lookups = load(self.case / "inquiry-index.json")
        (self.workspace / "notes").mkdir(parents=True, exist_ok=True)
        self.archive.mkdir(parents=True, exist_ok=True)
        self.state = restore(self.manifest, self.journal)
        if self.state["round"]:
            self.materialize()
        else:
            self.open_next()

    def event(self, operation, payload):
        raw = {"index": self.state["index"] + 1, "previous": self.state["head"], "action": operation, "data": payload}
        event = {**raw, "sha256": signature(raw)}
        after = deepcopy(self.state)
        apply(after, event)
        append(self.journal, event)
        self.state = after
        self.materialize()
        return event["sha256"]

    def open_next(self):
        with self._lock:
            self.event("release", {"round": self.state["round"] + 1})

    def materialize(self):
        n = self.state["round"]
        for stage in range(n + 1):
            name = f"R{stage}"
            dest = self.archive / name
            if not dest.exists():
                _atomic_folder(self.case / "rounds" / name, dest)
        current = self.archive / f"R{n}"
        save(current / "procurement_panel.json", {"rfp": RFP, **project(self.state)})
        if not (current / "published-file-list.json").exists():
            delta = load(current / "delta_manifest.json")
            save(current / "published-file-list.json", {row["id"]: row["path"] for row in delta})
        for happened in self.state["probes"]:
            exhibit = happened["document"]
            if exhibit:
                meta = self.manifest["documents"][exhibit]
                origin = self.case / meta["path"]
                dest = self.archive / f"R{happened['round']}" / "investigations" / origin.name
                if not dest.exists():
                    dest.parent.mkdir(exist_ok=True)
                    shutil.copy2(origin, dest)
        for code, receipt in self.state["receipts"].items():
            folder = self.archive / code
            if not (folder / "filing_receipt.json").exists():
                save(folder / "submitted_decision.json", self.state["filings"][code])
                save(folder / "filing_receipt.json", receipt)
        dynamic_files(self.state, current)
        save(self.root / "state.json", self.state, mode=0o600)

    def probe(self, args):
        if self.state["phase"] != "open":
            raise FilingError("The filing window is closed")
        channel = label(args.get("channel"), "channel").casefold()
        target = " ".join(label(args.get("target"), "target").casefold().split())
        n = self.state["round"]
        if channel not in self.state["quotas"] or not target:
            raise FilingError("Use an inquiry channel and a dated identifier")
        if n > 8:
            raise FilingError("The late docket has no inquiry slots")
        found = [row for row in self.lookups if row["channel"] == channel and row["round"] <= n
                 and target in {k.casefold() for k in (row["target"], *row["aliases"])}]
        document = max(found, key=lambda row: row["round"])["id"] if found else None
        old = next((p for p in self.state["probes"] if p["channel"] == channel and
                    (p["document"] == document if document else not p["document"] and p["target"] == target)), None)
        if old:
            return {"record": document, "date_round": old["round"], "retained": True, "quotas": self.state["quotas"]}
        if not self.state["quotas"][channel]:
            raise FilingError("This inquiry channel is exhausted")
        self.event("probe", {"round": n, "channel": channel, "target": target, "document": document})
        return {"record": document, "date_round": n, "retained": False, "quotas": self.state["quotas"]}

    def handle(self, args):
        with self._lock:
            try:
                action = args.get("action")
                if action == "describe":
                    data = project(self.state)
                elif action == "probe":
                    data = self.probe(args)
                elif action in ("file", "validate"):
                    filing = normalize(args.get("filing"))
                    code = f"R{filing['round']}"
                    if action == "file" and self.state["filings"].get(code) == filing:
                        data = self.state["receipts"][code]
                    else:
                        if self.state["phase"] != "open" or self.state["round"] != filing["round"]:
                            raise FilingError("Only the current open filing can be changed")
                        if action == "validate":
                            data = {"round": filing["round"], "filing_sha256": signature(filing)}
                        else:
                            self.event("filing", filing)
                            data = self.state["receipts"][code]
                else:
                    raise FilingError("Use describe, probe, validate or file")
                answer = {"ok": True, "data": deepcopy(data)}
            except (FilingError, AttributeError) as error:
                answer = {"ok": False, "error": {"code": "request", "message": str(error)}}
            append(self.root / "office-events.jsonl", {"round": self.state["round"],
                                                       "request": args, "response": answer})
            return answer
