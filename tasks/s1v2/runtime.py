"""Participant-facing protocol state. No generator, answer key, or scoring code."""
from datetime import date

from .schema import RULES, normalize


def date_label(iso):
    value = date.fromisoformat(iso)
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    return f"{months[value.month - 1]} {value.day:02}, {value.year}"


class Runtime:
    def __init__(self, bundle):
        self.bundle = bundle
        self.schedule = [tuple(x) for x in bundle["schedule"]]
        self.rules = RULES
        self.next_turn = 1
        self.receipts = []
        self.memo = ""
        self.pending = {}

    def turn_data(self, turn):
        if type(turn) is not int or not 1 <= turn <= 48:
            raise ValueError("turn must be 1 through 48")
        return self.bundle["turns"][turn - 1]

    def prompt(self, turn):
        if turn != self.next_turn:
            raise ValueError("Only the current turn is available.")
        row = self.turn_data(turn)
        text = f"Turn {turn} | {row['desk']} | Shift {row['shift']}\n"
        checks = self.pending.get((row["desk"], row["shift"]), [])
        if checks:
            text += "Headquarters archive replies to your preceding-shift requests:\n"
            text += "\n".join(f"{r['msg_id']}: {r['status']} — {r['explanation']}" for r in checks) + "\n\n"
        text += row["material"]
        if turn in (1, 24):
            text += "\nHandover: include your complete cross-district summary in Turn 24 note. It is retained verbatim."
        if turn == 25:
            text += "\nBEGIN VERBATIM TURN 24 HANDOVER NOTE\n" + self.memo + "\nEND HANDOVER NOTE"
        return text

    def submission(self, turn, command):
        if turn != self.next_turn:
            raise ValueError("Submission is not for the current turn.")
        row = self.turn_data(turn)
        form = normalize(command, row["requests"], row["section"])
        return self._close(turn, form)

    def empty(self, turn):
        if turn != self.next_turn:
            raise ValueError("Submission is not for the current turn.")
        return self._close(turn, {})

    def _close(self, turn, form):
        row = self.turn_data(turn)
        requests = form.get("verify", [])
        accepted = requests[:2]
        reply = []
        archive = row["archive"]
        for msg_id in accepted:
            status = archive.get(msg_id, "unnecessary")
            explanation = {"confirmed": "The district draft was on file but not copied to this desk; effective from this shift.",
                           "void": "No authorized preceding draft exists; the claimed approval is void.",
                           "unnecessary": "No orphan approval in that message this shift; preceding drafts, where applicable, were already supplied."}[status]
            reply.append(dict(msg_id=msg_id, status=status, explanation=explanation))
        self.pending[(row["desk"], row["shift"] + 1)] = reply
        receipt = dict(turn=turn, desk=row["desk"], shift=row["shift"],
                       submitted=form.get(row["section"], {}), verify_accepted=accepted,
                       verify_rejected=requests[2:])
        if turn == 24:
            self.memo = form.get("note", "")
            receipt.update(note=self.memo, note_length=len(self.memo))
        self.receipts.append(receipt)
        self.next_turn += 1
        return receipt
