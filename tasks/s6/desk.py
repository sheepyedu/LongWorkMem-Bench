"""Serialize seat calls and freeze every delivered receipt before returning it."""

import json
from copy import deepcopy
from threading import Lock

from tasks.s4.tools import integer

from . import festival
from .cards import CATALOG
from .game import Cup
from .input_contract import CURRENT_INPUT, guidance, rules
from .public import BASE


class Desk:
    def __init__(self, seed, root=None, input_version=1):
        if type(input_version) is not int or not 1 <= input_version <= CURRENT_INPUT:
            raise ValueError("Unsupported input contract")
        self.input_version = input_version
        self.game = Cup(
            seed,
            extended=input_version >= 4,
            masters=input_version >= 5,
            festival_mode=input_version >= 7,
            century_mode=input_version >= 8,
        )
        self.reflection_due = False
        self.root = root
        self.lock = Lock()
        self.note, self.revision = "", 0
        self.prior = None

    def dispatch(self, name, args):
        with self.lock:
            try:
                result = self.call(name, **args)
            except (ValueError, TypeError, KeyError) as exc:
                result = {"error": str(exc), "version": self.game.version}
            self.record(name, args, result)
            return result

    def record(self, name, args, result):
        if self.root:
            with (self.root / "trace/table.jsonl").open("a") as f:
                print(json.dumps([self.game.round, name, args, result]), file=f)
            if name == "notes" and "saved" in result:
                (self.root / "notebook.md").write_text(self.note)

    def next_round(self):
        if (
            self.reflection_due
            or not self.game.closed
            or self.game.round >= self.game.length
        ):
            raise ValueError("No next window")
        self.game.advance()
        self.record("director", {}, self.game.view())

    def view(self):
        state = self.game.view()
        if (
            self.input_version >= 3
            and self.game.round == self.game.length
            and self.game.closed
        ):
            state["season_record"] = deepcopy(self.game.results)
            if self.input_version >= 6:
                wins = sum(row["won"] for row in self.game.results)
                state["season_totals"] = {
                    "wins": wins,
                    "losses": len(self.game.results) - wins,
                }
        if self.reflection_due:
            state["reflection"] = {
                "revision": self.revision,
                "instruction": "The blind is settled. Append your lesson to notebook.md or explicitly skip with this revision before ending the window.",
            }
        return state

    def call(self, name, **args):
        if name == "act":
            version = integer(args.pop("version"))
            if self.prior and (version, args) == self.prior[:2]:
                return self.prior[2]
            if version != self.game.version:
                raise ValueError("Stale version. Read look.")
            op = args.get("op")
            fields = {
                "play": {"cards", "item"},
                "order": {"cards"},
                "discard": {"cards"},
                "buy": {"item"},
                "sell": {"item"},
                "lock": {"item"},
                "lease": {"item"},
                "activate": {"item"},
                "bid": {"amount"},
            }
            if self.game.century and op in ("register", "load"):
                fields[op] = {"item"}
            if self.game.festival and op in ("collect", "pick", "join", "redeem"):
                fields[op] = {"item"}
            if self.input_version >= 5 and op in ("cut", "recut", "pledge", "allocate"):
                fields[op] = {"item"}
            if self.input_version >= 4 and op in ("charter", "nominate", "exercise"):
                fields[op] = {"item"}
            if op == "renew" and self.input_version >= 2 and "item" in args:
                if args["item"] != self.game.lease:
                    raise ValueError("Named Joker does not match the current lease.")
                fields["renew"] = {"item"}
            if set(args) - {"op"} - fields.get(op, set()):
                raise ValueError("Unexpected fields for this operation")
            normalized = dict(args)
            if "amount" in normalized:
                normalized["amount"] = integer(normalized["amount"])
            receipt = self.game.act(**normalized)
            if self.game.masters and "blind" in receipt:
                self.reflection_due = True
            result = {"receipt": receipt, "state": self.view()}
            self.prior = version, args, result
            return result
        if self.game.festival and name == "list_files":
            prefix = args.get("prefix", "")
            if not isinstance(prefix, str):
                raise ValueError("Expected a path prefix.")
            paths = [
                path for path in festival.files(self.game) if path.startswith(prefix)
            ]
            offset = integer(args.get("offset", 0))
            return {"total": len(paths), "paths": paths[offset : offset + 20]}
        if self.game.festival and name == "read_file":
            return {
                "path": args["path"],
                "contents": deepcopy(festival.read_file(self.game, args["path"])),
            }
        if name == "look" and not args:
            return self.view()
        if name in ("history", "inspect") and not isinstance(
            args.get("query", ""), str
        ):
            raise ValueError("Search query must be text.")
        if name == "history":
            query = args.get("query", "").lower()
            records = [
                (k, v)
                for k, v in self.game.docs.items()
                if query in (k + json.dumps(v)).lower()
            ]
            offset = integer(args.get("offset", 0))
            return {"total": len(records), "records": records[offset : offset + 12]}
        if name == "inspect":
            query = args.get("query", "").lower()
            return {
                **BASE,
                "rules": rules(self.input_version),
                **(
                    {"clarifications": guidance(self.input_version)}
                    if self.input_version >= 2
                    else {}
                ),
                "catalog_trigger_effect_value": {
                    k: v for k, v in CATALOG.items() if query in k.lower()
                },
            }
        if name == "notes":
            op = args.get("op", "read")
            if (
                op == "skip"
                and self.reflection_due
                and integer(args.get("revision")) == self.revision
            ):
                self.reflection_due = False
                return {"skipped": True, "round": self.game.round}
            if op == "read":
                return {
                    "file": "notebook.md",
                    "revision": self.revision,
                    "text": self.note,
                }
            if (
                op not in ("replace", "append")
                or integer(args.get("revision")) != self.revision
            ):
                raise ValueError(
                    "Read notes for current revision; use append or replace."
                )
            value = args.get("text")
            if not isinstance(value, str):
                raise ValueError("text required")
            if self.reflection_due and not value.strip():
                raise ValueError("Write a lesson or explicitly skip reflection.")
            self.reflection_due = False
            self.note = value if op == "replace" else self.note + value
            self.revision += 1
            return {"saved": True, "revision": self.revision}
        raise ValueError("Unknown operation or unexpected arguments")
