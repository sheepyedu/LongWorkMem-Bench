"""Isolated public desk state; no generator, expected answers or scoring code."""
from copy import deepcopy
from datetime import date
import re
from .schema import RULES, normalize

def date_label(iso):
    return date.fromisoformat(iso).strftime("%b %d, %Y")

class Runtime:
    def __init__(self, bundle):
        self.bundle = deepcopy(bundle)
        self.schedule = [tuple(x) for x in bundle["schedule"]]
        self.rules = RULES
        self.next_turn = 1
        self.receipts, self.dispatches, self.returning = [], [], []
        self.pending, self.notebook = {}, {}
        self.seen, self.quarantined = set(), set()
        self.stock = {r["lot_id"]: r["available"] for r in bundle["lots"]}
        self.opened = None

    def turn_data(self, turn):
        if type(turn) is not int or not 1 <= turn <= 48:
            raise ValueError("turn must be 1 through 48")
        return self.bundle["turns"][turn-1]

    def prompt(self, turn):
        if turn != self.next_turn:
            raise ValueError("Only the current turn is available")
        self.opened = turn
        r = self.turn_data(turn)
        return f"Window {turn}/48 open: {r['desk']}, Shift {r['shift']} ({r['mode']}). Inspect your inbox and warehouse board, then call submit_window to seal this shift."

    def _current(self):
        if self.opened is None:
            raise ValueError("No window open")
        if self.opened != self.next_turn:
            raise ValueError("Window already sealed; wait for the next opening notice")
        return self.turn_data(self.opened)

    def tool(self, name, arguments):
        if not isinstance(arguments, dict):
            raise ValueError("Tool arguments must be an object")
        if name == "s1v2_submit_window" and self.opened is not None and self.opened < self.next_turn:
            return dict(status="already_sealed", turn=self.opened)
        r = self._current()
        allowed = {
            "s1v2_desk_status": set(), "s1v2_warehouse_board": set(),
            "s1v2_inbox_list": {"scope", "shift", "channel", "offset", "limit"},
            "s1v2_inbox_read": {"ids"}, "s1v2_notes": {"action", "key", "text"},
            "s1v2_submit_window": {"orders", "register", "verify", "quarantine_lots", "note"}}
        if name not in allowed or set(arguments)-allowed[name]:
            raise ValueError("Unknown tool or arguments")
        if name == "s1v2_desk_status":
            return dict(turn=self.opened, desk=r["desk"], shift=r["shift"], mode=r["mode"], section=r["section"],
                        requests=r["requests"], verify_receipts=self.pending.get((r["desk"], r["shift"]), []),
                        submission_format="orders: five strings for shipping, four for historical_audit; register: four; optional verify and quarantine_lots")
        if name == "s1v2_warehouse_board":
            return self.board(self.opened)
        unlocked = [d for d in self.bundle["documents"] if d["unlock_turn"] <= self.opened]
        if name == "s1v2_inbox_list":
            scope = arguments.get("scope", "current_district")
            if scope not in ("current_district", "league_wide", "all"):
                raise ValueError("Unknown inbox scope")
            shift, channel = arguments.get("shift"), arguments.get("channel")
            if shift is not None and (type(shift) is not int or not 1 <= shift <= 8):
                raise ValueError("shift must be 1..8")
            if channel is not None and channel not in ("email", "chat", "phone", "radio", "slip"):
                raise ValueError("Unknown channel")
            docs = [d for d in unlocked if (scope != "current_district" or d["desk"] == r["desk"])
                    and (scope != "league_wide" or d["league_wide"])
                    and (shift is None or d["shift"] == shift) and (channel is None or d["channel"] == channel)]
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
            index = {d["doc_id"]: d for d in unlocked}
            if any(x not in index for x in ids):
                raise ValueError("Unknown or locked doc ID")
            self.seen.update(ids)
            return dict(messages=[{k: v for k, v in index[x].items() if k not in ("unlock_turn", "league_wide")} for x in ids])
        if name == "s1v2_notes":
            action, key = arguments.get("action"), arguments.get("key")
            if action == "list":
                return dict(keys=sorted(self.notebook))
            if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", key):
                raise ValueError("Use a simple notebook key, not a path")
            if action == "read":
                return dict(key=key, text=self.notebook.get(key, ""))
            if action == "delete":
                self.notebook.pop(key, None)
            elif action in ("write", "append"):
                text = arguments.get("text")
                if not isinstance(text, str) or len(text) > 2000000:
                    raise ValueError("text must be a string up to 2 million characters")
                self.notebook[key] = (self.notebook.get(key, "") if action == "append" else "") + text
            else:
                raise ValueError("Unknown notes action")
            return dict(status="saved", key=key)
        return self.submission(self.opened, arguments)

    def board(self, turn):
        r = self.turn_data(turn)
        returns, history = {}, {}
        for dispatch in self.returning:
            key = dispatch["lot_id"], dispatch["return_turn"]
            returns[key] = returns.get(key, 0) + 1
        for dispatch in self.dispatches:
            key = dispatch["turn"], dispatch["desk"], dispatch["phase"], dispatch["lot_id"]
            history.setdefault(key, []).append(dispatch["team"])
        return dict(lots=[dict(x, available=0 if x["lot_id"] in self.quarantined else self.stock[x["lot_id"]]) for x in self.bundle["lots"]],
                    returning=[dict(lot_id=lot,return_turn=due,quantity=n) for (lot,due),n in sorted(returns.items())],
                    quarantined=sorted(self.quarantined),
                    dispatch_history=[dict(turn=t,desk=desk,phase=phase,lot_id=lot,teams=sorted(teams),quantity=len(teams))
                                      for (t,desk,phase,lot),teams in sorted(history.items())],
                    opening_roster=r["opening_roster"],
                    warehouse_slips=r["warehouse_slips"], standard_capacities=r["standard_capacities"])

    def submission(self, turn, command):
        if turn != self.next_turn:
            raise ValueError("Submission is not for the current turn")
        r = self.turn_data(turn)
        form = deepcopy(normalize(command, r["requests"], r["section"], physical=r["mode"] == "orders"))
        quarantine = set(form["quarantine_lots"])
        if quarantine-set(self.stock):
            raise ValueError("Unknown quarantine lot")
        stock = dict(self.stock)
        dispatched = []
        if r["mode"] == "orders":
            for team, phases in form["orders"].items():
                for phase, values in phases.items():
                    lot = values[4]
                    if not isinstance(lot, str) or lot not in stock or not lot.startswith(values[0]+"-"):
                        raise ValueError("lot_id must belong to the submitted kit")
                    if lot in self.quarantined | quarantine or stock[lot] < 1:
                        raise ValueError("Lot unavailable or quarantined: " + lot)
                    stock[lot] -= 1
                    dispatched.append(dict(turn=turn, desk=r["desk"], team=team, phase=phase, kit=values[0], lot_id=lot,
                                           return_turn=turn+10 if r["shift"] in (4, 5) else None))
        self.stock = stock
        self.quarantined.update(quarantine)
        self.dispatches.extend(dispatched)
        self.returning.extend(x for x in dispatched if x["return_turn"] is not None)
        due = [x for x in self.returning if x["return_turn"] <= turn]
        for x in due:
            if x["lot_id"] not in self.quarantined:
                self.stock[x["lot_id"]] += 1
        self.returning = [x for x in self.returning if x["return_turn"] > turn]
        verify = form["verify"]
        self.pending[(r["desk"], r["shift"]+1)] = [dict(msg_id=x, status=r["archive"].get(x, "unnecessary")) for x in verify[:2]]
        receipt = dict(turn=turn, desk=r["desk"], shift=r["shift"], submitted=form[r["section"]],
                       verify_accepted=verify[:2], verify_rejected=verify[2:], quarantine_lots=sorted(quarantine),
                       dispatched=deepcopy(dispatched), returns_processed=len(due), status="sealed")
        self.receipts.append(receipt)
        self.next_turn += 1
        return deepcopy(receipt)
