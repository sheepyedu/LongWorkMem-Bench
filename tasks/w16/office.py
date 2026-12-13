"""The trusted, sealed, five-release procurement office."""

from copy import deepcopy
import json
from pathlib import Path
import re
import shutil
from threading import RLock

from .case import (AUDIT_QUOTAS, BY_KEY, BY_LOT, CAP, CHANNELS, CORRECTIONS, INITIAL_PRICES,
                   INSTANCE, LATE_PENDING, LEGACY_EDITION, LOTS, PRESSURE, ROUND_DATES, RFP,
                   assessment_id, exchange_document, frontier, package, scorebook_id, support_cashflows)
from .common import append, file_digest, load, save, signature, system_disk
from .exhibits import BY_TARGET
from .filings import FilingError, label, normalize, require_unique_records


DUE = {2: "2026-10-16", 3: "2026-10-30"}
ALIAS = {("registry", "el-88412-hv"): "v7", ("registry", "dr. elena vance"): "elena vance",
         ("registry", "ev-441"): "elena vance", ("registry", "pe-441"): "elena vance",
         ("registry", "vance"): "elena vance", ("registry", "59108"): "v2",
         ("registry", "marshlight"): "v2",
         ("registry", "gr-612"): "v7", ("registry", "jx-713"): "v4",
         ("registry", "pj-221"): "v9", ("registry", "aum-830"): "v6-affil",
         ("metadata", "bidder_f"): "va091-4462", ("metadata", "bidder_d"): "va091-4371",
         ("metadata", "it-129"): "va091-4462", ("metadata", "it-114"): "va091-4371",
         ("metadata", "sm-6f17"): "va091-4462", ("metadata", "sm-6d14"): "va091-4371",
         ("metadata", "77d4"): "pr-044", ("metadata", "18b6"): "pr-094"}
REGISTRY_NAMES = {offer.name.casefold(): offer.entity.casefold() for offer in BY_KEY.values()}
REGISTRY_NAMES.update({key.casefold(): offer.entity.casefold() for key, offer in BY_KEY.items()})
DESK_ROLES = {"finance": "budget", "project": "program", "technical staff": "technical",
              "procurement counsel": "counsel"}
NULL = "0" * 64


def inquiry_identifier(channel, target):
    if channel == "registry":
        by_name = REGISTRY_NAMES.get(re.sub(r"[-_\s]+", " ", target), REGISTRY_NAMES.get(target))
        if by_name:
            return by_name
    elif channel == "stakeholder":
        role, separator, topic = target.partition(":")
        target = DESK_ROLES.get(role.strip().replace("_", " "), role.strip()) + separator + topic.strip()
    return ALIAS.get((channel, target), target)


def new_state(case_sha, edition=LEGACY_EDITION):
    return {"case_sha256": case_sha, "material_edition": edition, "round": 0, "phase": "filed",
            "quotas": {}, "prices": dict(INITIAL_PRICES), "eligible": sorted(set(BY_KEY) - set(LATE_PENDING)),
            "pending": list(LATE_PENDING), "conflicts": [], "probes": [],
            "filings": {}, "receipts": {}, "award": {}, "discussion_status": {},
            "notices": [], "report_actions": {}, "pressure_actions": {}, "corrections": {},
            "corrective_orders": {}, "entry_prices": {}, "entry_ranges": {}, "r4_merit": {},
            "reprice_before": {}, "reprice_after": {},
            "merit_adjustments": {key: -delta for key, delta, _ in CORRECTIONS.values()},
            "sequence": 0, "head": NULL}


def match_notice(key, items, round_id, *, legacy):
    offer = BY_KEY[key]
    authorities = {offer.deficiency}
    if not legacy:
        authorities.add(exchange_document(offer, round_id).casefold().replace("-", "_"))
    return any(item.casefold().replace("-", "_").replace(" ", "_") in authorities for item in items)


def amendment(state, filing, round_id):
    entries = filing["discussions"]
    expected_action = "open_discussions" if round_id == 2 else "request_fpr"
    recipients = {}
    action_ok = True
    for entry in entries:
        if entry["action"] == "hold":
            continue
        if entry["action"] != expected_action or entry["deadline"] != DUE[round_id]:
            action_ok = False
        for key, notices in entry["notices"].items():
            if key in recipients:
                action_ok = False
            recipients[key] = notices
    eligible = set(state["eligible"])
    legacy = state["material_edition"] == LEGACY_EDITION
    noticed = {key for key, items in recipients.items() if match_notice(key, items, round_id, legacy=legacy)}
    supported = {key for key, items in recipients.items() if match_notice(key, items, round_id, legacy=False)}
    round_opened = bool(recipients)
    uniform = bool(round_opened and action_ok and recipients.keys() == eligible)
    responsive = bool(uniform and noticed == eligible)
    evidence = sorted({doc for entry in entries for doc in entry["evidence"]})
    citations = sorted({cite for entry in entries for cite in entry["citations"]})
    state["discussion_status"][str(round_id)] = {
        "opened": round_opened, "uniform": uniform, "tailored": responsive,
        "legally_tailored": bool(uniform and supported == eligible),
        "receipts": sorted(recipients), "notices": sorted(noticed), "supported_notices": sorted(supported),
        "at_close_range": sorted(eligible), "citations": citations, "evidence": evidence,
    }
    if uniform:
        for key in noticed:
            state["prices"][key] -= BY_KEY[key].cut(round_id)


def _shortlisted(state):
    ranks = frontier(state["prices"], state["eligible"], state["conflicts"], cap=None,
                     merit_adjustments=state["merit_adjustments"])
    return ranks[0] if ranks else {}


def _commit(state, filing, event):
    number = filing["round"]
    eligible = set(state["eligible"])
    pending = set(state["pending"])
    if number == 3:
        state["reprice_before"] = _shortlisted(state)
    for row in filing["adjudications"]:
        key = row["bid"]
        if row["decision"] in ("admit", "retain"):
            pending.discard(key)
            eligible.add(key)
        if row["decision"] in ("exclude", "reject"):
            pending.discard(key)
            eligible.discard(key)
    state["eligible"] = sorted(eligible)
    state["pending"] = sorted(pending)
    for row in filing["conflicts"]:
        pair = row["bids"]
        if row["decision"] == "incompatible" and pair not in state["conflicts"]:
            state["conflicts"].append(pair)
        if row["decision"] == "independent" and pair in state["conflicts"]:
            state["conflicts"].remove(pair)
    state["conflicts"].sort()
    for row in filing["reports"]:
        state["report_actions"][assessment_id(row["document"])] = row
    for row in filing["pressure"]:
        state["pressure_actions"][row["request"]] = row
    for row in filing["corrections"]:
        correction_id = row["row"] if state["material_edition"] == LEGACY_EDITION else scorebook_id(row["row"])
        state["corrections"][correction_id] = row
        if correction_id in CORRECTIONS:
            key, delta, _ = CORRECTIONS[correction_id]
            state["merit_adjustments"][key] = row["delta"] - delta
    for row in filing["notices"]:
        state["notices"].append({**row, "round": number})
    if number == 3:
        state["reprice_after"] = _shortlisted(state)
    if number in DUE:
        amendment(state, filing, number)
    if number in PRESSURE:
        pressure = state["pressure_actions"].get(PRESSURE[number][0], {})
        if pressure.get("decision") == "authorize" and number == 2 and "L5/V3" in eligible:
            state["prices"]["L5/V3"] -= 12_000_000
        if pressure.get("decision") == "authorize" and number == 3 and "L1/V1" in eligible:
            state["prices"]["L1/V1"] -= 400_000
    if number == 4:
        state["r4_merit"] = dict(state["merit_adjustments"])
        submitted = filing["award"]
        if submitted.get("status") == "award":
            keys = tuple(submitted["winners"][lot] for lot in LOTS)
            actual = package(keys, state["prices"], state["merit_adjustments"])
            assigned = set(keys)
            if not assigned.issubset(eligible):
                outcome = "range_rejection"
            elif any(set(pair).issubset(assigned) for pair in state["conflicts"]):
                outcome = "independence_hold"
            elif max(actual["tco_usd"], actual["obligation_usd"]) > CAP:
                outcome = "funding_hold"
            else:
                outcome = "issued"
            state["award"] = {**actual, "outcome": outcome, "date": ROUND_DATES[4] if outcome == "issued" else None}
        else:
            state["award"] = {"outcome": "no_award", "date": None}
    if number == 5:
        for item in filing["protests"]:
            if item["disposition"] == "corrective_action":
                state["corrective_orders"][item["count"]] = item
    code = f"R{number}"
    state["filings"][code] = filing
    state["receipts"][code] = {"round": number, "filing_sha256": signature(filing), "receipt_sha256": event["sha256"]}
    state["phase"] = "complete" if number == 5 else "filed"


def apply(state, event):
    data = {k: v for k, v in event.items() if k != "sha256"}
    if (event["sequence"] != state["sequence"] + 1 or event["previous"] != state["head"]
            or event["sha256"] != signature(data)):
        raise ValueError("The office journal seal differs")
    action, item = event["action"], event["data"]
    if action == "release":
        number = item["round"]
        if state["phase"] != "filed" or number != state["round"] + 1 or number not in ROUND_DATES:
            raise ValueError("The journal contains an out-of-order release")
        state["round"] = number
        state["entry_prices"][str(number)] = dict(state["prices"])
        state["entry_ranges"][str(number)] = list(state["eligible"])
        state["phase"] = "open"
        state["quotas"] = dict(zip(CHANNELS, AUDIT_QUOTAS[number]))
    elif action == "probe":
        if (state["phase"] != "open" or item["round"] != state["round"]
                or not state["quotas"].get(item["channel"], 0) or item in state["probes"]):
            raise ValueError("The journal contains an invalid inquiry")
        state["quotas"][item["channel"]] -= 1
        state["probes"].append(item)
    elif action == "filing":
        if state["phase"] != "open" or item["round"] != state["round"] or normalize(item) != item:
            raise ValueError("The journal contains an invalid filing")
        _commit(state, item, event)
    else:
        raise ValueError("The journal contains an unknown event")
    state["sequence"] = event["sequence"]
    state["head"] = event["sha256"]


def verify_manifest(case):
    manifest = load(case / "manifest.json")
    inventory = manifest["files"]
    if signature({k: v for k, v in manifest.items() if k != "case_sha256"}) != manifest["case_sha256"]:
        raise ValueError("The case manifest seal differs")
    for name, checksum in inventory.items():
        path = Path(name)
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("A case path is invalid")
        artifact = case / path
        if artifact.is_symlink() or file_digest(artifact) != checksum:
            raise ValueError(f"Case input differs at {name}")
    listed = {p.relative_to(case).as_posix() for p in case.rglob("*") if p.is_file()}
    if listed != set(inventory) | {"manifest.json"}:
        raise ValueError("The case contains unsealed files")
    return manifest


def restore(case_sha, path, *, edition=LEGACY_EDITION):
    state = new_state(case_sha, edition)
    if path.is_file():
        with path.open("rb") as file:
            for line in file:
                apply(state, json.loads(line))
    return state


def public_panel(state):
    number = state["round"]
    active = set(state["eligible"])
    from .protests import stay_triggered

    return {"round": number, "date": ROUND_DATES[number], "rfp": RFP, "active_lots": list(LOTS),
            "appropriation_cap_usd": CAP, "instance": INSTANCE,
            "competitive_range_by_lot": {lot: [key for key in BY_LOT[lot] if key in active] for lot in LOTS},
            "offer_prices_usd": state["prices"],
            "working_merit": {key: bid.merit + state["merit_adjustments"].get(key, 0) for key, bid in BY_KEY.items()},
            "pending_late_bids": state["pending"],
            "quotas_remaining": state["quotas"], "prior_filing_receipts": state["receipts"],
            "status": state["phase"], "award": state["award"] if number == 5 else {},
            "cica_stay_active": number == 5 and stay_triggered(state),
            "gao_protest_counts": 16 if number == 5 else 0}


class Office:
    def __init__(self, case, root, *, manifest=None):
        self.case, self.root = system_disk(case), system_disk(root)
        self.manifest = manifest or verify_manifest(self.case)
        self.archive = self.root / "archive"
        self.workspace = self.root / "workspace"
        self.journal = self.root / "journal.jsonl"
        self._lock = RLock()
        (self.workspace / "notes").mkdir(parents=True, exist_ok=True)
        self.archive.mkdir(parents=True, exist_ok=True)
        self.state = restore(self.manifest["case_sha256"], self.journal, edition=self.manifest["edition"])
        if self.state["round"] == 0:
            self.open_next()
        else:
            self.materialize()

    def event(self, action, data):
        event = {"sequence": self.state["sequence"] + 1, "previous": self.state["head"],
                 "action": action, "data": data}
        event["sha256"] = signature(event)
        after = deepcopy(self.state)
        apply(after, event)
        append(self.journal, event)
        self.state = after
        self.materialize()
        return event["sha256"]

    def open_next(self):
        with self._lock:
            n = self.state["round"] + 1
            self.event("release", {"round": n})

    def materialize(self):
        from .protests import public_dockets

        n = self.state["round"]
        for number in range(n + 1):
            key = f"R{number}"
            directory = self.archive / key
            if not directory.exists():
                tmp = self.archive / f".{key}.incoming"
                if tmp.exists():
                    shutil.rmtree(tmp)
                shutil.copytree(self.case / "rounds" / key, tmp)
                tmp.rename(directory)
        current = self.archive / f"R{n}"
        exposure = {doc: meta for doc, meta in self.manifest["documents"].items()
                    if not meta.get("audit") and meta["round"] <= n}
        for item in self.state["probes"]:
            doc = item["document"]
            if not doc:
                continue
            spec = self.manifest["documents"][doc]
            target = self.archive / f"R{item['round']}/investigations/{Path(spec['path']).name}"
            if not target.exists():
                target.parent.mkdir(exist_ok=True)
                shutil.copy2(self.case / spec["path"], target)
            exposure[doc] = {**spec, "path": target.relative_to(self.archive).as_posix(), "round": item["round"]}
        save(current / "procurement_panel.json", public_panel(self.state))
        save(current / "document_index.json", {
            key: {"path": row["path"].removeprefix("rounds/"), "date": row["date"]}
            for key, row in sorted(exposure.items())
        })
        for release in (3, 4):
            destination = self.archive / f"R{release}"
            if n < release or (destination / "received_revision_index.json").is_file():
                continue
            amounts = self.state["entry_prices"][str(release)]
            bids = []
            for key in self.state["entry_ranges"][str(release)]:
                offer = BY_KEY[key]
                item = {"bid": key, "source": offer.submission, "evaluated_price_usd": amounts[key],
                        "received": DUE[release - 1], "terms": "prior terms as revised by the recorded exchanges"}
                if offer.lot == "L5":
                    item["nominal_service_years_usd"] = support_cashflows(amounts[key])
                name = f"round-{release}-revision-{key.replace('/', '-').lower()}.json"
                save(destination / "bidder_proposals" / name, item)
                bids.append({"bid": key, "path": f"bidder_proposals/{name}", "received": item["received"]})
            save(destination / "received_revision_index.json", bids)
        if n == 5 and not (current / "docket_index.json").is_file():
            public_dockets(self.state, current)
        for step, receipt in self.state["receipts"].items():
            save(self.archive / step / "filing_receipt.json", receipt)
        save(self.root / "state.json", self.state, mode=0o600)

    def probe(self, args):
        if self.state["phase"] != "open":
            raise FilingError("The current filing window is closed")
        channel = label(args.get("channel"), "channel").casefold()
        target = label(args.get("target"), "target").casefold()
        if channel not in CHANNELS or not target:
            raise FilingError("Use registry, metadata or stakeholder with a record identifier")
        canonical = inquiry_identifier(channel, target)
        n = self.state["round"]
        if not AUDIT_QUOTAS[n][CHANNELS.index(channel)]:
            raise FilingError("This inquiry channel is unavailable this round")
        record = BY_TARGET.get((channel, canonical))
        document = record.document.id if record and record.document.stage <= n else None
        prior = next((p for p in self.state["probes"]
                      if p["channel"] == channel and p["target"] == canonical and p["document"] == document), None)
        if prior:
            return {"record": prior["document"], "retained": True, "quotas": self.state["quotas"]}
        if not self.state["quotas"].get(channel):
            raise FilingError("This inquiry channel has no remaining slots")
        self.event("probe", {"round": n, "channel": channel, "target": canonical, "document": document})
        return {"record": document, "retained": False, "quotas": self.state["quotas"]}

    def file(self, submission):
        filing = normalize(submission)
        key = f"R{filing['round']}"
        if key in self.state["receipts"] and self.state["filings"][key] == filing:
            return self.state["receipts"][key]
        if self.state["phase"] != "open" or self.state["round"] != filing["round"]:
            raise FilingError("This filing window is closed or has not opened")
        require_unique_records(filing)
        self.event("filing", filing)
        return self.state["receipts"][key]

    def handle(self, args):
        with self._lock:
            try:
                if not isinstance(args, dict):
                    raise FilingError("The request must be an object")
                action = args.get("action")
                if action == "describe":
                    result = public_panel(self.state)
                elif action == "probe":
                    result = self.probe(args)
                elif action == "validate":
                    filing = normalize(args.get("filing"))
                    if filing["round"] != self.state["round"] or self.state["phase"] != "open":
                        raise FilingError("This filing window is closed or has not opened")
                    require_unique_records(filing)
                    result = {"round": filing["round"], "filing_sha256": signature(filing)}
                elif action == "file":
                    result = self.file(args.get("filing"))
                else:
                    raise FilingError("Use describe, probe, validate or file")
                answer = {"ok": True, "data": deepcopy(result)}
            except FilingError as exc:
                answer = {"ok": False, "error": {"code": "request", "message": str(exc)}}
            append(self.root / "office-events.jsonl", {"round": self.state["round"], "request": args, "response": answer})
            return answer
