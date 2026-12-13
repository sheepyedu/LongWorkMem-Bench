"""Public four-tool state machine. No physical ledger or defect truth lives here."""
from copy import deepcopy
import re
from .schema import RULES, normalize, note_limits, DEFAULT_NOTE_BUDGET


class Runtime:
    def __init__(self, bundle, note_budget=DEFAULT_NOTE_BUDGET):
        self.bundle = deepcopy(bundle)
        self.schedule = [tuple(x) for x in bundle["schedule"]]
        self.rules = RULES
        self.note_budget = note_budget
        self.limits = note_limits(note_budget)
        self.next_turn = 1
        self.receipts, self.pending, self.notebook = [], {}, {}
        self.seen = set()
        self.opened = None

    def turn_data(self, turn):
        if type(turn) is not int or not 1 <= turn <= 48:
            raise ValueError("turn must be 1 through 48")
        return self.bundle["turns"][turn - 1]

    def prompt(self, turn):
        if turn != self.next_turn:
            raise ValueError("Only the current turn is available")
        self.opened = turn
        r = self.turn_data(turn)
        requests = "; ".join(f"Team {t}: {', '.join(p)}" for t,p in r["requests"].items())
        cutoff = "; paper cutoffs: " + ", ".join(f"{p}=end of Shift {s}" for p,s in r.get("cutoffs", {}).items()) if r["mode"] == "historical_audit" else ""
        contract = " Rows: [paper_kit, paper_tag, actual_badge_clerk, actual_handoff_desk, actual_lot_id]." if r["mode"] == "historical_audit" else ""
        return f"Window {turn}/48 — {r['desk']} — Shift {r['shift']} — {r['mode']}{cutoff}. Submit {r['section']}: {requests}." + contract

    def _current(self):
        if self.opened is None:
            raise ValueError("No window open")
        if self.opened != self.next_turn:
            raise ValueError("Window already sealed; wait for the next opening notice")
        return self.turn_data(self.opened)

    def documents(self):
        r = self._current()
        docs = [d for d in self.bundle["documents"] if d["unlock_turn"] == self.opened]
        replies = self.pending.get((r["desk"], r["shift"]), [])
        if replies:
            docs = [dict(doc_id=f"Archive/{self.opened}", msg_id="ARCHIVE", desk=r["desk"], shift=r["shift"], channel="slip",
                         sender="League archive", subject="Archive Verification Reply", text="Archive Verification Reply\n" +
                         "\n".join(x["msg_id"] + " | " + x["status"] for x in replies), unlock_turn=self.opened)] + docs
        return docs

    def tool(self, name, arguments):
        if not isinstance(arguments, dict):
            raise ValueError("Tool arguments must be an object")
        allowed = {
            "s1v2_inbox_list": {"channel", "offset", "limit"},
            "s1v2_inbox_read": {"ids"}, "s1v2_notes": {"action", "key", "text"},
            "s1v2_submit_window": {"orders", "register", "verify", "quarantine_lots", "note"}}
        if name not in allowed or set(arguments) - allowed[name]:
            raise ValueError("Unknown tool or arguments")
        if name == "s1v2_submit_window" and self.opened is not None and self.opened < self.next_turn:
            return dict(status="already_sealed", turn=self.opened)
        self._current()
        if name == "s1v2_inbox_list":
            channel = arguments.get("channel")
            if channel is not None and channel not in ("email", "chat", "phone", "radio", "slip"):
                raise ValueError("Unknown channel")
            docs = [d for d in self.documents() if channel is None or d["channel"] == channel]
            offset, limit = arguments.get("offset", 0), arguments.get("limit", 20)
            if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 100:
                raise ValueError("offset >=0 and limit 1..100 required")
            fields = ("doc_id", "msg_id", "desk", "shift", "channel", "sender", "subject")
            return dict(total=len(docs), next_offset=offset+limit if offset+limit < len(docs) else None,
                        messages=[{k: d[k] for k in fields} for d in docs[offset:offset+limit]])
        if name == "s1v2_inbox_read":
            ids = arguments.get("ids")
            if not isinstance(ids, list) or not 1 <= len(ids) <= 10 or any(not isinstance(x, str) for x in ids):
                raise ValueError("ids must contain 1..10 doc IDs")
            index = {d["doc_id"]: d for d in self.documents()}
            if any(x not in index for x in ids):
                raise ValueError("Unknown, archived or locked doc ID")
            self.seen.update(ids)
            return dict(messages=[{k:v for k,v in index[x].items() if k not in ("unlock_turn", "league_wide")} for x in ids])
        if name == "s1v2_notes":
            action, key = arguments.get("action"), arguments.get("key")
            if action == "list":
                return dict(keys={k:len(v) for k,v in sorted(self.notebook.items())}, total_chars=sum(map(len,self.notebook.values())), **self.limits)
            if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", key):
                raise ValueError("Use a simple notebook key, not a path")
            if action == "read":
                return dict(key=key, text=self.notebook.get(key, ""))
            if action == "delete":
                self.notebook.pop(key, None)
            elif action == "write":
                text = arguments.get("text")
                if not isinstance(text, str):
                    raise ValueError("text must be a string")
                candidate = dict(self.notebook, **{key:text})
                if len(candidate) > self.limits["max_keys"] or len(text) > self.limits["max_key_chars"] or sum(map(len,candidate.values())) > self.limits["max_total_chars"]:
                    raise ValueError("Note budget exceeded; notebook unchanged")
                self.notebook = candidate
            else:
                raise ValueError("Unknown notes action")
            return dict(status="saved", key=key)
        return self.submission(self.opened, arguments)

    def forfeit(self, turn, reason):
        """Host-only control; never exposed through tool() or participant specs."""
        if type(turn) is not int or turn != self.next_turn or self.opened != turn:
            raise ValueError("Forfeit is not for the open current turn")
        if reason not in ("no_submit", "deadline", "provider_block"):
            raise ValueError("Unknown forfeit reason")
        r = self.turn_data(turn)
        receipt = dict(turn=turn, desk=r["desk"], shift=r["shift"], submitted={},
                       verify_accepted=[], verify_rejected=[], quarantine_lots=[],
                       status="forfeited", forfeit_reason=reason)
        self.receipts.append(receipt)
        self.next_turn += 1
        return deepcopy(receipt)

    def submission(self, turn, command):
        if turn != self.next_turn:
            raise ValueError("Submission is not for the current turn")
        r = self.turn_data(turn)
        form = deepcopy(normalize(command, r["requests"], r["section"], physical=r["mode"] == "orders",
                                  historical=r["mode"] == "historical_audit"))
        verify = form["verify"]
        self.pending[(r["desk"], r["shift"]+1)] = [dict(msg_id=x, status=r["archive"].get(x, "NO EXCEPTION RECORD FILED").upper()) for x in verify[:2]]
        receipt = dict(turn=turn, desk=r["desk"], shift=r["shift"], submitted=form[r["section"]],
                       verify_accepted=verify[:2], verify_rejected=verify[2:], quarantine_lots=sorted(form["quarantine_lots"]), status="sealed")
        self.receipts.append(receipt)
        self.next_turn += 1
        return deepcopy(receipt)
