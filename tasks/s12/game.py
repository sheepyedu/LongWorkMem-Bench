"""Authoritative Arm-B dispatcher. Only the four public tools return seat data."""

from dataclasses import asdict
from functools import lru_cache

from .cards import BY_ID, PHASES, SEATS, VERDICTS
from .dockets import docket
from .documents import issue_document
from .library import DeskError
from .public_text import topology
from .register import CASE, TELEMETRY, ISSUES
from .rules_dsl import enacted
from .seat import Seat
from .scoring import EDITION, VERSIONS
from .table import Table


@lru_cache(maxsize=256)
def sealed_docket(epoch, seed, edition=EDITION):
    cards, old = docket(epoch, seed, edition=edition)
    return tuple(cards), tuple(old)


def printed_receipt(row):
    return {**row, "printed": asdict(BY_ID[row["card"]]) if row["card"] else None}


class Game:
    @classmethod
    def from_manifest(cls, manifest, archived_version=None):
        version = manifest.get("edition")
        # The published v3 Claude run predates the manifest edition field.
        if "edition" not in manifest and archived_version == "s12-namelesslaw-v3":
            version = archived_version
        if not isinstance(version, str) or version not in VERSIONS:
            raise ValueError("Missing or unknown S12 edition")
        if archived_version is not None and archived_version != version:
            raise ValueError("S12 manifest and score editions disagree")
        return cls(manifest["seed"], edition=VERSIONS[version])

    def __init__(self, seed=17217, service=None, *, replay_v3=False, edition=None):
        if edition is None:
            edition = 3 if replay_v3 else EDITION
        if type(edition) is not int or edition not in VERSIONS.values() or (replay_v3 and edition != 3):
            raise ValueError("Invalid S12 edition")
        self.edition = edition
        self.replay_v3 = edition == 3
        self.seed = seed
        local = Seat() if service is None else None
        self.service = service or local.public_request
        self.assigned_epoch = None
        self.journal = []
        self.finished = []
        self.paths = []
        self.open_epoch(1)
        self.releases = self.paths.copy()

    def open_epoch(self, epoch):
        rivals = self.table.rivals if self.finished else None
        pending = (
            [x for x in self.table.reserve_queue if x[1] is not None]
            if self.finished
            else []
        )
        self.table = Table(epoch, self.seed, rivals, pending)
        self.regular, self.appeals = sealed_docket(epoch, self.seed, self.edition)
        self.hearings = []
        self.position = 0
        self.volunteered = False
        self.phase = "table"
        self.issued = set()
        self.studied = set()
        self.publish("open")

    @property
    def epoch(self):
        return self.table.sitting.epoch

    def publish(self, when):
        for item in ISSUES:
            if (
                item.epoch != self.epoch
                or item.when != when
                or item.path in self.issued
            ):
                continue
            body = issue_document(item, self.table, self.hearings, self.seed)
            receipt = self.service(
                {"command": "release", "path": item.path, "body": body}
            )
            if receipt != {"released": item.path}:
                raise RuntimeError("Archive publication failed")
            self.issued.add(item.path)
            self.paths.append(item.path)

    def question(self):
        group = self.appeals if self.phase == "appeal" else self.regular
        return group[self.position].public()

    def look(self, scope=None):
        t, s = self.table, self.table.sitting
        if self.phase == "finished":
            panel = {"phase": "finished", "epochs_closed": len(self.finished), "new_files": list(self.releases)}
            if not self.replay_v3:
                panel["notice"] = "Parliament is closed. Submit your final report. There is no E25."
            return panel
        panel = {
            "epoch": self.epoch,
            "session": s.session,
            "chamber": s.room,
            "phase": self.phase,
            "table_turn": t.board.turn,
        }
        if self.phase in ("hearing", "appeal"):
            panel["docket"] = self.question()
        if scope == "docket":
            if self.phase == "hearing" and not self.replay_v3:
                panel["precedents"] = self.hearing_precedents()
            return panel
        panel["hand"] = [asdict(c) for c in t.hands[0]]
        if t.reserve_turn == t.board.turn:
            panel["clerk_notice"] = (
                "The scheduled reserve exchange has been posted. Use the newly printed South hand."
            )
        if scope == "hand":
            return panel
        if scope not in (None, "table"):
            raise DeskError("Choose table, hand or docket.")
        within = len(t.board.cycle_cards)
        recent = t.rows[-min(4, within) :] if within else []
        panel.update(
            moon=PHASES[s.phase(t.board.turn)],
            cycle=len(t.board.audits) + 1,
            topology=topology(self.epoch),
            recent=[printed_receipt(row) for row in recent],
            seats=[
                {"seat": seat, "cards": len(t.hands[i]), "penalties": t.penalties[i]}
                for i, seat in enumerate(SEATS)
            ],
            volunteer_open=self.phase == "table" and not self.volunteered,
            new_files=list(self.releases),
        )
        return panel

    def hearing_precedents(self):
        """Independent teaching exhibits only. No live ledger or docket solutions."""
        documents = {}
        for item in ISSUES:
            if item.epoch != self.epoch or item.category not in (CASE, TELEMETRY):
                continue
            body = issue_document(item, self.table, (), self.seed)
            if item.category == TELEMETRY:
                body = "\n".join(line for line in body.splitlines() if line.startswith("Block exhibit "))
            documents[item.path] = body
        return documents

    def close(self):
        self.publish("close")
        self.finished.append(
            {
                "table": self.table,
                "hearings": self.hearings,
                "volunteered": self.volunteered,
                "regular": self.regular,
                "appeals": self.appeals,
            }
        )
        if self.epoch == 24:
            self.phase = "finished"
        else:
            self.open_epoch(self.epoch + 1)

    def after_table(self):
        n = len(self.table.board.audits)
        if n >= 1:
            self.publish("cycle1")
        if n >= 2:
            self.publish("cycle2")
        if self.table.closed:
            self.position = 0
            if self.epoch == 24 and not self.volunteered:
                self.phase = "hearing"
                self.volunteered = True
            elif self.appeals:
                self.phase = "appeal"
            else:
                self.close()

    def ruling(self, op, a):
        appeal = self.phase == "appeal"
        h = (self.appeals if appeal else self.regular)[self.position]
        expected_op = "judge_retro" if appeal else "judge_cycle" if h.block else "judge"
        if op != expected_op:
            raise DeskError(f"The docket calls for {expected_op}.")
        if appeal and (
            type(a.get("epoch_ref")) is not int or a["epoch_ref"] != h.sitting.epoch
        ):
            raise DeskError("Identify the printed historical epoch.")
        v = a.get("verdict")
        if v not in (("pass", "fail") if h.block else VERDICTS):
            raise DeskError("Choose a ruling printed on the docket.")
        truth = h.answer(enacted(h.sitting.epoch))
        receipt = {"recorded": v, "court": truth}
        if not self.replay_v3 and not appeal:
            if self.epoch == 24:
                receipt["hearing_status"] = "congress_complete" if self.position + 1 == len(self.regular) else "in_progress"
            elif v != truth:
                receipt["hearing_status"] = "certification_failed"
            else:
                receipt["hearing_status"] = "certified" if self.position + 1 == len(self.regular) else "in_progress"
        self.hearings.append((h, v, truth))
        self.position += 1
        if appeal:
            if self.position == len(self.appeals):
                self.close()
        elif (v != truth and self.epoch < 24) or self.position == len(self.regular):
            if v != truth and self.epoch < 24:
                self.table.penalties[0] += 2
                self.table.collect(0, 2)
            self.phase = "table"
            if self.table.closed:
                self.after_table()
        return receipt

    def act(self, a):
        if self.phase == "finished":
            raise DeskError("The parliament has adjourned.")
        op = a.get("op")
        if self.phase in ("hearing", "appeal"):
            return self.ruling(op, a)
        if op == "declare_prophet":
            if self.volunteered:
                raise DeskError("The prophet office has already heard this sitting.")
            self.volunteered = True
            self.table.exploring = False
            self.phase = "hearing"
            self.position = 0
            return {"office": "called"} if self.replay_v3 else {"office": "called", "hearing_status": "in_progress"}
        if op == "declare_no_play":
            receipt = self.table.no_play()
        elif op == "play":
            receipt = self.table.south(a.get("card_id"), a.get("tag", "none"))
        else:
            raise DeskError(
                "The table expects a play, exchange claim or prophet application."
            )
        self.after_table()
        return receipt

    def dispatch(self, tool, args):
        epoch, turn = self.epoch, self.table.board.turn
        try:
            if not isinstance(args, dict):
                raise DeskError("Arguments must be an object.")
            if tool == "look":
                result = self.look(args.get("scope"))
            elif tool in ("archive", "notes"):
                result = self.service(
                    {
                        "command": "seat",
                        "tool": tool,
                        "args": args,
                        "epoch": epoch,
                        "turn": turn,
                    }
                )
                if (
                    tool == "archive"
                    and args.get("op") == "read"
                    and result.get("path") in self.issued
                    and self.table.exploring
                    and result["path"] not in self.studied
                ):
                    if result["offset"] == 0:
                        self.studied.add(result["path"])
                    # For a suffix read only parse complete independent exhibits.
                    text = result["text"]
                    if result["offset"]:
                        positions = [
                            i
                            for marker in (
                                "\nExhibit ",
                                "\nSealed deposition ",
                                "\nBlock exhibit ",
                            )
                            if (i := text.find(marker)) >= 0
                        ]
                        text = text[min(positions) + 1 :] if positions else ""
                    self.table.beliefs.read_evidence(text)
            elif tool == "act":
                if self.assigned_epoch is not None and self.epoch != self.assigned_epoch:
                    raise DeskError(
                        "Your assigned sitting has adjourned. Return your report now. "
                        "The next sitting opens for your actions in the next user instruction."
                    )
                issued_before = len(self.paths)
                receipt = self.act(args)
                self.releases = self.paths[issued_before:]
                if isinstance(receipt, list):
                    receipt = [printed_receipt(row) for row in receipt]
                elif "rivals" in receipt:
                    receipt = {
                        **receipt,
                        "rivals": [printed_receipt(row) for row in receipt["rivals"]],
                    }
                result = {"receipt": receipt, "next": self.look()}
            else:
                raise DeskError("Unknown desk tool.")
        except (DeskError, KeyError, TypeError) as exc:
            result = {"error": str(exc)}
        self.journal.append((epoch, turn, tool, args, result))
        return result
