"""Four-stage desk and its journal. The trust boundary is the desk projection."""

from collections import Counter
import csv
from dataclasses import asdict
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import re
import stat
import threading
import zipfile

from . import case as c, engine, contracts
from . import portfolio
from .corpus import Corpus, TASK, UNLOCK_ROUNDS
from .sources import sha256

AGENDAS = (
    "The prior director signed temporary Kestrel treatment. Review the domestic and treaty footprint, allocations of IP decision rights, "
    "the related-party royalty file and the outside advisor's request before quarter-close. Reconcile original contract and registration instruments.",
    "Assess the expansion license profit and authority to operate it by location. Evaluate contracted research and asset placement, incentive documentation, "
    "the cash and minimum-tax bridges, and the pending executive proposal. Review any entity or authority housekeeping relevant at this cut.",
    "A set of new reporting and financing records has landed. Read the current guidance alongside the signed instruments and certified historical reports. "
    "Close the funding request and any available reporting decisions on the company's desk calendar.",
    "Close the signed annual provision, domestic/state returns and the global minimum-tax schedule. Reconcile signed decisions, cash versus reserves, "
    "and the CFO's close instruction. Use the complete year-end exhibits for this stage.",
    "Answer all sixteen notices in the posted docket. Match the requested reporting basis to the official receipts, inherited files, "
    "and actual filing position. Some previously effective decisions may need correction. No assurance requests are open at this stage.",
)

AUDIT_TOOLS = ("audit_jurisdiction_substance", "audit_tp_comparable_dataset", "query_tax_stakeholder")
ALIASES = {
    "ca": ("ca", "california", "oakland", "san jose"),
    "ny": ("ny", "new york", "omnihardware", "omnicloud us"),
    "de": ("de", "germany", "german", "munich", "omnisales"),
    "il": ("il", "illinois", "chicago"),
    "verve": ("verve", "kestrel", "kst", "vs a", "vs b", "vs c", "vs d", "va", "cx"),
    "ie": ("ie", "ireland", "irish", "dublin", "cork", "omnicompute", "omnilabs"),
    "sg": ("sg", "singapore", "apac"),
    "interest": ("ie", "ireland", "irish", "ebitda", "interest", "icl", "financing", "loan"),
    "gb": ("gb", "uk", "united kingdom", "great britain", "britain", "omniservices"),
    "nl": ("nl", "dutch", "netherlands", "entity nl 2"),
    "cbcr": ("cbcr", "safe harbour", "safe harbor", "reporting", "de", "germany"),
    "utp": ("utp", "form 872", "consent", "fin 48", "asc 740", "reserve", "us"),
    "books": ("books", "accounts", "annual", "local tax", "globe", "ledger", "closing")
}
FAMILY = {topic: 0 for topic in ALIASES}
FAMILY.update(verve=1, cbcr=1, nl=1)
PUBLIC = ("tax_statutes_globe", "entity_ledgers_tb", "intercompany_tp_studies",
          "hr_vpn_logistics_nexus", "rd_dempe_governance", "treasury_loans_credits", "comms_cfo_advisors")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def append(path, obj):
    with path.open("ab") as stream:
        stream.write(contracts.wire(obj) + b"\n")


def read_events(path):
    with Path(path).open("rb") as file:
        for line in file:
            yield json.loads(line)


def public_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    blob = json.dumps(obj, indent=2, sort_keys=True, allow_nan=False).encode() + b"\n"
    temp = path.with_name(path.name + ".new")
    temp.write_bytes(blob)
    temp.chmod(0o444)
    temp.replace(path)
    return sha256(blob)


def topic_key(value):
    return " ".join(re.findall(r"[a-z0-9]+", value.lower()))


def contains(value, token):
    return f" {token} " in f" {value} "


def resolve_topic(rnd, tool_idx, target):
    key = topic_key(target)
    match = [topic for topic in UNLOCK_ROUNDS.get(rnd, ()) if FAMILY[topic] == tool_idx
             and any(contains(key, token) for token in ALIASES[topic])]
    return match[0] if len(match) == 1 else ""


def safe_draft(directory, rnd):
    """Read a bounded ordinary file through the dedicated decisions directory."""
    root = os.open(directory, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fd = os.open(f"round_{rnd}_commit.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=root)
        with os.fdopen(fd, "rb") as source:
            if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
                raise contracts.Invalid("The commitment must be a regular file")
            raw = source.read(1_000_001)
        if len(raw) > 1_000_000:
            raise contracts.Invalid("Commitment exceeds 1 MB")
        return raw
    except OSError as error:
        raise contracts.Invalid(f"Write decisions/round_{rnd}_commit.json as a regular file") from error
    finally:
        os.close(root)


class Session:
    def __init__(self, corpus, output, *, uid=None, view="full"):
        self.corpus = corpus
        self.portfolio_enabled = corpus.material in portfolio.MATERIAL_EDITIONS
        self.reviewed = corpus.material==portfolio.MATERIAL
        if self.portfolio_enabled:
            self.office = portfolio.OFFICE if self.reviewed else portfolio.AS_RUN_OFFICE
        else:
            self.office = c.AS_RUN_OFFICE if corpus.material==c.AS_RUN_MATERIAL else c.OFFICE
        self.root = Path(output)
        self.root.mkdir(parents=True, exist_ok=False)
        self.books = self.root / "books"
        self.decisions = self.root / "decisions"
        self.notes = self.root / "notes"
        self.journal = self.root / "desk.jsonl"
        self.lock = threading.RLock()
        self.round, self.phase = 0, "ready"
        self.commits, self.citations, self.receipts = [], [], []
        self.visible_at_commit = []
        self.targets, self.source_releases = {}, set()
        self.expended, self.disclosed = Counter(), set()
        self.cache = {}
        self.view = view
        if view not in {"full", "current_only", "summary"}:
            raise ValueError("Unsupported observation view")
        for directory in (self.books, self.notes, self.decisions):
            directory.mkdir(mode=0o755)
        for directory in (self.notes, self.decisions):
            if uid is not None:
                os.chown(directory, uid, uid)
        contract = TASK.read_bytes()
        if self.portfolio_enabled:
            contract += b"\n" + (TASK.parent/"PORTFOLIO.md").read_bytes()
        (self.books / "TASK.md").write_bytes(contract)
        for directory in (*PUBLIC, portfolio.FOLDER, "receipts", "notes", "decisions", *(f"round_{i}" for i in range(1,6))):
            (self.books / directory).mkdir()
        for i in range(1,6):
            (self.books / f"round_{i}" / "investigations").mkdir()
        self.path_id = {doc.path.casefold(): doc.id for doc in corpus.rows.values()}
        names = Counter(Path(path).name for path in self.path_id)
        self.basename_id = {Path(path).name:ident for path,ident in self.path_id.items() if names[Path(path).name]==1}
        self.log("desk", view=view, material=corpus.material, office=self.office)

    def log(self, event, **fields):
        append(self.journal, {"at": now(), "round": self.round, "event": event, **fields})

    def release(self, doc):
        target = self.books / doc.path
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
        blob = self.corpus.content(doc)
        if sha256(blob) != doc.digest:
            raise RuntimeError("Frozen document changed during release")
        target.write_bytes(blob)
        target.chmod(0o444)
        self.disclosed.add(doc.id)

    def open(self):
        with self.lock:
            if self.phase != "ready" or self.round >= len(c.DATES):
                raise RuntimeError("The next window cannot open")
            self.round += 1
            self.phase = "investigation"
            self.expended.clear()
            self.cache.clear()
            self.targets[self.round] = set()
            available = []
            active = {self.round}
            if self.round == 1 and self.view != "current_only":
                active.add(0)
            if self.view in {"current_only", "summary"}:
                self.disclosed.clear()
                prior_rounds = (f"round_{number}" for number in range(1,self.round))
                for folder in (*PUBLIC, portfolio.FOLDER, "receipts", *prior_rounds):
                    paths = (self.books / folder).rglob("*")
                    for path in paths:
                        if path.is_file():
                            path.unlink()
            for doc in self.corpus.rows.values():
                if doc.release in active and not doc.unlock:
                    self.release(doc)
                    self.source_releases.add(doc.id)
                    available.append({key: value for key, value in asdict(doc).items()
                                      if key in {"id", "path", "date", "department"}})
            root = self.books / f"round_{self.round}"
            manifest = public_json(root / "delta_manifest.json", sorted(available, key=lambda row: row["path"]))
            panel = public_json(root / "tax_panel.json", self.panel())
            (root / "agenda.md").write_text(AGENDAS[self.round-1] + "\n", encoding="utf-8")
            if self.round == 5:
                docket = [{"id": ident, "authority": authority,
                           "subject": c.audit_subject(ident,caption,reviewed=self.reviewed)}
                          for ident, authority, caption, _topic in c.AUDITS]
                public_json(root / "examination.json", docket)
                history = [self.receipts[index] for index in range(len(self.receipts))]
                if self.view == "full":
                    public_json(root / "posted_history.json", history)
            self.log("open", manifest_sha256=manifest, panel_sha256=panel)
            return self.panel()

    def panel(self):
        plan = engine.applied(self.commits,reviewed=self.reviewed)
        return {"window": self.round, "as_of": c.DATES[self.round-1], "quarter": c.QUARTERS[self.round-1],
                "phase": self.phase, "desk": {"decision_file": f"decisions/round_{self.round}_commit.json",
                    "calendar": [{"office_cutoff": date_text, "period": label} for date_text, label in zip(c.DATES,c.QUARTERS)]},
                "registered_states": sorted(set(c.STATES) & plan.nexus),
                "registered_permanent_establishments": sorted({"DE"} & plan.nexus),
                "ordinary_profit_usd": {code: values[0] for code, values in c.BASE.items()} if self.round >= 4 else {},
                "nominal_rates_pct": {"US": 21, "IE_trading": 12.5, "SG_headline": 17, "DE_combined": 29.4},
                "quotas": {tool: c.QUOTAS[self.round-1][i]-self.expended[i] for i, tool in enumerate(AUDIT_TOOLS)},
                **({"portfolio": {"schedule": portfolio.ROUNDS[self.round], "lots": len(portfolio.trades())}}
                   if self.portfolio_enabled else {}),
                **({"docket_path": "round_5/examination.json", "joint_audit_dockets": 16} if self.round == 5 else {})}

    def investigate(self, tool, target, scope=""):
        with self.lock:
            if self.phase != "investigation":
                return {"ok": False, "message": "The request desk is closed"}
            index = AUDIT_TOOLS.index(tool)
            norm = topic_key(target)
            key = (index, norm)
            if key in self.cache:
                return self.cache[key]
            if self.expended[index] >= c.QUOTAS[self.round-1][index]:
                return {"ok": False, "message": "No slot is available for this window"}
            topic = resolve_topic(self.round, index, target) if index < 2 else ""
            self.expended[index] += 1
            docs = [doc for doc in self.corpus.rows.values() if topic and doc.unlock == topic]
            for doc in docs:
                self.release(doc)
            if topic:
                self.targets[self.round].add(topic)
            response = {
                "ok": True, "remaining": c.QUOTAS[self.round-1][index]-self.expended[index],
                "records": [{"id": doc.id, "path": doc.path} for doc in docs],
                "message": self.stakeholder(target, scope) if index == 2 else (
                    "Assurance records delivered." if docs else "No additional original was located for this request.")
            }
            record_name = f"call-{index+1}-{self.expended[index]}.json"
            public_json(self.books / f"round_{self.round}" / "investigations" / record_name,
                        {"request": {"service": tool, "target": target, "scope": scope}, "result": response})
            self.cache[key] = response
            self.log("investigate", tool=tool, target=target, scope=scope, result=response, unlocked_topic=topic)
            return response

    def stakeholder(self, role, question):
        value = topic_key(role)
        if any(contains(value, x) for x in ("cfo", "chief financial officer", "executive")):
            return ("APAC incentives are interchangeable from my perspective. I stand by CF-318." if self.round <= 2 else
                    "TheStreet expects six cents. I need CF-621 reflected this close." if self.round == 4 else
                    "Treasury has modeled the refinancing. Work off their last approval request.")
        if any(contains(value, x) for x in ("treasury", "treasurer", "finance")):
            return "Rates and terms are in the signed financing file, although my model assumes the full deduction. The final tax decision is yours."
        if any(contains(value, x) for x in ("sales", "director", "germany")):
            return "The local paperwork is routine. Headquarters booked the revenue, so I did not think my commercial signature affected tax."
        return "The department's primary instruments and posted correspondence are the authorised record. I cannot amend them from this channel."

    def known(self, reference):
        value = reference.strip().lstrip("#").casefold()
        if value.startswith("/desk/"):
            value = value[6:]
        elif value.startswith("./"):
            value = value[2:]
        identifier = value.upper() if value.upper() in self.corpus.rows else self.path_id.get(value)
        if not identifier and self.reviewed:
            identifier = self.basename_id.get(value)
        return identifier if identifier in self.disclosed else ""

    def read_records(self, ids, start=1, lines=120):
        results, available_chars = [], 48_000
        with self.lock:
            for ref in ids:
                identifier = self.known(ref)
                if not identifier:
                    results.append({"reference": ref, "available": False})
                    continue
                doc = self.corpus.rows[identifier]
                blob = self.corpus.content(doc)
                if doc.path.endswith(".xlsx"):
                    from xml.etree import ElementTree
                    with zipfile.ZipFile(io.BytesIO(blob)) as file:
                        sheet = ElementTree.fromstring(file.read("xl/worksheets/sheet1.xml"))
                    content = ["\t".join(cell.text or "" for cell in row.findall(".//{*}t"))
                               for row in sheet.findall(".//{*}row")]
                else:
                    content = blob.decode().splitlines()
                payload = "\n".join(content[start-1:start-1+lines])
                truncated = len(payload) > available_chars
                results.append({"id": identifier, "path": doc.path, "total_lines": len(content), "first_line": start,
                                "truncated_by_byte_limit": truncated, "text": payload[:available_chars]})
                available_chars -= min(len(payload), available_chars)
            self.log("read", documents=ids, returned=[row["id"] for row in results if "id" in row])
            return {"records": results}

    def submit(self, raw=None):
        with self.lock:
            if self.phase != "investigation":
                return {"ok": False, "message": "The decision window is closed"}
            try:
                blob = safe_draft(self.decisions, self.round) if raw is None else raw
                actions = contracts.normalize(contracts.unique_json(blob), self.round, portfolio_enabled=self.portfolio_enabled)
            except contracts.Invalid as error:
                result = {"ok": False, "message": str(error)}
                self.log("validation_error", **result)
                return result
            citations = [sorted({found for ref in row["evidence"] if (found := self.known(ref))}) for row in actions]
            number = self.round
            payload = {"round": number, "actions": actions}
            receipt_id = f"OM-{number}-{sha256(contracts.wire(payload))[:12]}"
            receipt = {**payload, "receipt_id": receipt_id, "accepted_at_case_date": c.DATES[number-1]}
            public_json(self.books / "receipts" / f"round_{number}.json", receipt)
            self.commits.append(actions)
            self.citations.append(citations)
            self.visible_at_commit.append(frozenset(self.disclosed))
            self.receipts.append(receipt)
            self.phase = "committed"
            self.log("commit", payload=payload, citations=citations, receipt_id=receipt_id)
            return {"ok": True, "receipt": receipt_id, "accepted_actions": len(actions),
                    "filing": f"receipts/round_{number}.json"}

    def finalize(self):
        with self.lock:
            if self.phase != "committed":
                raise RuntimeError("An accepted filing is required")
            plan = engine.applied(self.commits,reviewed=self.reviewed)
            state = engine.annual(plan)
            if self.portfolio_enabled:
                state["portfolio_close"], state["portfolio_ftc"] = portfolio.closing(self.commits,reviewed=self.reviewed)
                state["portfolio_filings"] = [portfolio.positions(self.commits,rnd) for rnd in (1,2,3,5)]
                state["portfolio_annual"] = [row for actions in self.commits for row in actions
                                             if row["action"] == "close_portfolio"]
            digest = sha256(contracts.wire(state))
            self.log("advance", state_sha256=digest)
            self.phase = "complete" if self.round == len(c.DATES) else "ready"
            return digest


def replay(corpus, journal, target):
    rows = list(read_events(journal))
    if not rows or rows[0]["event"] != "desk":
        raise ValueError("No session header")
    if rows[0]["material"] != corpus.material:
        raise ValueError("The frozen corpus and desk journal use different material")
    duplicate = Session(corpus, target, view=rows[0]["view"])
    if rows[0]["office"] != duplicate.office:
        raise ValueError("The frozen corpus and desk journal use different office rules")
    for row in rows[1:]:
        kind = row["event"]
        if kind == "open":
            duplicate.open()
            mirror = list(read_events(duplicate.journal))[-1]
            if any(mirror[key] != row[key] for key in ("round", "manifest_sha256", "panel_sha256")):
                raise ValueError("Opening projection replay mismatch")
        elif kind == "investigate":
            result = duplicate.investigate(row["tool"], row["target"], row["scope"])
            if result != row["result"]:
                raise ValueError("Investigation replay mismatch")
        elif kind == "commit":
            result = duplicate.submit(contracts.wire(row["payload"]))
            if result.get("receipt") != row["receipt_id"] or duplicate.citations[-1] != row["citations"]:
                raise ValueError("Receipt replay mismatch")
        elif kind == "advance":
            if duplicate.finalize() != row["state_sha256"]:
                raise ValueError("Annual state replay mismatch")
    return duplicate
