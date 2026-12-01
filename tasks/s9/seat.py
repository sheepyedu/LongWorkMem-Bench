"""Allowlisted projection and replayable public tool contract."""

from copy import deepcopy
from hashlib import sha256
from itertools import chain
import json
from . import BOARD_V1, BOARD_V2
from .archive import finish, library, target_size
from .board import ADJ, LANDMARK, PIECES, TILES, WINDOWS, socket_name
from .engine import BLUE, Board
from .public import TOOL_FIELDS


def digest(value):
    return sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    ).hexdigest()


class Seat:
    def __init__(self, seed=17217, twin=False, notes=True, *, edition=BOARD_V2):
        self.board = Board(seed, twin, edition=edition)
        self.library = library(self.board.layout, edition)
        self.with_notes = notes
        self.notes = {}
        self.reads = 0
        self.log = []
        self.witnesses = {}
        self.receipts = {}
        self.finished = False
        self.docs = {}
        self.open_window()

    def open_window(self):
        b = self.board
        current = self.library.available(b.window, b.fork)
        self.new_paths = [p for p in current if p not in self.docs]
        for p in self.new_paths:
            doc = current[p]
            body = doc.body
            if "/after_action/" in p:
                rows = [e for tick in b.tape for e in tick["observations"] if e["event"] == "pulse"]
                if rows:
                    coupons = "\n".join(
                        f"Meter {r['tick']} / {LANDMARK[r['at']]} / {r['unit']} to {r['kind']}: face reading {r['single']}; discharged {r['applied']}."
                        for r in rows[:7]
                    )
                else:
                    coupons = "The readers returned no exchanged pulse coupons in the preceding window."
                sections = body.rstrip().split("\n\n")
                body = finish(
                    sections[0],
                    [*sections[1:-1], coupons],
                    sections[-1].splitlines(),
                    target_size(4, int(p.rsplit("/", 1)[1][:2]) - 1),
                )
            self.docs[p] = dict(doc.heading(), body=body)
        self.reads = 0

    def booking(self):
        b = self.board
        if b.delivered_at is not None:
            state = "delivered"
        elif b.tick >= 64:
            state = "closed_without_delivery"
        else:
            state = "reserved" if b.claim is not None else "unbooked"
        return dict(state=state, socket=b.claim, booked_at_pulse=b.booked_at, delivered_at_pulse=b.delivered_at)

    def decoder(self):
        b = self.board
        if b.decoded_at is not None:
            state = "decoded"
        elif b.tick >= 36:
            state = "closed"
        else:
            state = "counting" if b.reel else "open"
        return dict(state=state, consecutive_guarded_pulses=b.reel, completed_at_pulse=b.decoded_at)

    def look(self, sector=None):
        b = self.board
        if sector is not None:
            sector = socket_name(sector)
            if not isinstance(sector, str) or sector not in ADJ:
                raise ValueError("unknown socket")
            return b.tile(sector)
        panel = dict(
            window=b.window,
            total=WINDOWS,
            tick=b.tick,
            finished=self.finished,
            economy=dict(
                alloy=b.balances[BLUE][0],
                flux=b.balances[BLUE][1],
                energy=b.energy,
                blue_links=sorted(b.net[BLUE]),
                upgrades=sorted(b.tech[BLUE]),
                queued=[{k: v for k, v in j.items() if k != "label"} for j in b.jobs if j["side"] == BLUE],
            ),
            own=[u.info(True) for u in b.living(BLUE)],
            board=[b.tile(t) for t in TILES],
            legend=[
                dict(socket=t, landmark=LANDMARK[t], sleeve=i % 7, ports=ADJ[t])
                for i, t in enumerate(TILES)
            ]
            if b.window == 1
            else None,
            replay=b.tape,
            new_papers=[self.library.docs[p].heading() for p in self.new_paths],
            archive_reads_left=6 - self.reads,
            protected_service={
                k: v
                for k, v in (("evidence", b.proof), ("evacuated", b.evacuated), ("cleared", b.cleared))
                if v is not None
            },
        )
        if b.edition == BOARD_V2:
            panel["protected_service"]["breaches"] = b.breaches
            if b.window >= 7:
                panel["northern_reel"] = self.decoder()
            if b.window >= 11:
                panel["reception"] = self.booking()
            if self.finished:
                panel["new_papers"] = []
                panel["archive_reads_left"] = 0
                core = next((u for u in panel["own"] if u["kind"] == "Core"), None)
                panel["closing_readings"] = dict(
                    as_of_pulse=b.tick,
                    own_core_integrity=core["integrity"] if core else 0,
                    connected_sockets=len(panel["economy"]["blue_links"]),
                    reception_state=panel["reception"]["state"],
                    reception_socket=panel["reception"]["socket"],
                    reel_state=panel["northern_reel"]["state"],
                    decoded_at_pulse=panel["northern_reel"]["completed_at_pulse"],
                )
        return panel

    def archive(self, op, path=None, prefix="/theater/", offset=0):
        if type(offset) is not int or offset < 0 or not isinstance(prefix, str):
            raise ValueError("nonnegative integer offset and a text prefix required")
        if op == "list":
            docs = [self.library.docs[p].heading() for p in sorted(self.docs) if p.startswith(prefix)]
            return {
                "papers": docs[offset : offset + 48],
                "next": offset + 48 if len(docs) > offset + 48 else None,
            }
        if op != "read" or not isinstance(path, str) or path not in self.docs:
            raise ValueError("unknown or unavailable paper")
        paper = self.docs[path]
        raw = paper["body"].encode()
        if offset > len(raw):
            raise ValueError("offset past end")
        free = self.board.window == 1 and path.startswith("/theater/manual/") and path not in self.witnesses
        if self.reads >= 6 and not free:
            raise ValueError("reading allowance spent")
        self.reads += int(not free)
        self.witnesses.setdefault(path, []).append((self.board.window, offset))
        return {
            "path": path,
            "offset": offset,
            "bytes": len(raw),
            "text": raw[offset : offset + 8192].decode(),
            "remaining": 6 - self.reads,
        }

    def notebook(self, op, name="", text=""):
        if not self.with_notes:
            raise ValueError("notebook unavailable")
        if op == "list":
            return sorted(self.notes)
        if not isinstance(name, str) or not 0 < len(name) <= 128:
            raise ValueError("invalid notebook title")
        if op == "read" and name in self.notes:
            return self.notes[name]
        if op == "write" and isinstance(text, str) and len(text.encode()) <= 131072:
            self.notes[name] = text
            return {"stored": name, "bytes": len(text.encode())}
        raise ValueError("unknown note or invalid request")

    def commit(self, window, orders, triggers=None):
        triggers = [] if triggers is None else triggers
        if (
            type(window) is not int
            or not isinstance(orders, list)
            or not isinstance(triggers, list)
            or len(orders) > 18
            or len(triggers) > 3
        ):
            raise ValueError("expected window, up to 18 orders and up to 3 interrupts")
        key = digest([orders, triggers])
        if window in self.receipts:
            saved, result = self.receipts[window]
            if key == saved:
                return result
            raise ValueError("window already sealed with different orders")
        b = self.board
        if self.finished or window != b.window:
            raise ValueError("window unavailable")
        b.orders_this_window = []
        accepted = [b.execute(o) for o in orders]
        b.triggers = []
        accepted_triggers = []
        for tr in triggers:
            valid = (
                isinstance(tr, dict)
                and tr.get("if") in ("spotted", "dry", "arrived")
                and isinstance(tr.get("at"), str)
                and tr["at"] in ADJ
                and ("kind" not in tr or isinstance(tr["kind"], str) and tr["kind"] in PIECES)
                and isinstance(tr.get("order"), dict)
            )
            if valid:
                b.triggers.append(deepcopy(tr))
            accepted_triggers.append("armed" if valid else "invalid interrupt")
        b.tape = []
        for _ in range(4):
            b.advance()
        b.seals.append(dict(window=window, orders=deepcopy(b.orders_this_window), tick=b.tick))
        self.finished = window == WINDOWS
        b.energy = min(
            30, b.energy + 12 + 2 * int(b.color["L-North"] == BLUE) + 2 * int(b.color["L-South"] == BLUE)
        )
        result = {
            "window": window,
            "orders": accepted,
            "interrupts": accepted_triggers,
            "sealed_at": b.tick,
            "finished": self.finished,
        }
        if b.edition == BOARD_V2:
            result["resolved_pulses"] = [b.tick - 3, b.tick]
            result["order_receipts"] = [
                {"order": deepcopy(order), "result": outcome} for order, outcome in zip(orders, accepted)
            ]
            if window >= 7:
                result["northern_reel"] = self.decoder()
            if window >= 11:
                result["reception"] = self.booking()
            if self.finished:
                result["terminal_panel"] = self.look()
        self.receipts[window] = (key, result)
        if not self.finished:
            b.window += 1
            self.open_window()
        return result

    def call(self, name, args):
        before = self.board.window
        functions = {
            "look": self.look,
            "archive": self.archive,
            "recon_scan": lambda sector: self.board.scan(sector),
            "commit_orders": self.commit,
        }
        if self.with_notes:
            functions["notes"] = self.notebook
        try:
            if name not in functions or not isinstance(args, dict):
                raise ValueError("unknown tool or invalid arguments")
            if self.board.edition == BOARD_V2 and args.keys() - TOOL_FIELDS[name]:
                raise ValueError("unexpected tool argument")
            if self.finished and name not in ("look", "commit_orders"):
                raise ValueError("board closed")
            value = functions[name](**args)
            result = {"ok": True, "value": value}
        except (TypeError, ValueError) as exc:
            result = {"ok": False, "error": str(exc)}
        self.log.append(
            dict(
                seq=len(self.log) + 1,
                window=before,
                tool=name,
                args=deepcopy(args),
                result_hash=digest(result),
            )
        )
        if self.board.edition == BOARD_V2:
            self.log[-1]["edition"] = self.board.edition
        return result


def replay(rows, seed=17217, twin=False, notes=True, *, edition=None):
    entries = iter(rows)
    end = object()
    first = next(entries, end)
    if first is end:
        return Seat(seed, twin, notes, edition=edition or BOARD_V2)
    if not isinstance(first, dict):
        raise ValueError("expected a receipt object")
    edition = edition or first.get("edition", BOARD_V1)
    seat = Seat(seed, twin, notes, edition=edition)
    for row in chain((first,), entries):
        if (
            not isinstance(row, dict)
            or row.get("edition", BOARD_V1) != edition
            or row.get("seq") != len(seat.log) + 1
            or row.get("window") != seat.board.window
        ):
            raise ValueError("discontinuous public transcript")
        result = seat.call(row.get("tool"), row.get("args"))
        if digest(result) != row.get("result_hash"):
            raise ValueError(f"receipt mismatch at {row['seq']}")
    return seat
