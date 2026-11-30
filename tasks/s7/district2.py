"""Second edition: original dialogue context and structured review."""

import re
from collections import defaultdict, deque
from copy import deepcopy

from tasks.protocol import S7_DISTRICT_REVIEW_EDITION as EDITION

from . import district as legacy
from .district_questions2 import CASES, REPORTS

BRIEF = (
    "You are the sole investigator. Explore all six intakes, seek clues in side collections, "
    "record speaker, fact and record ID, and compare accounts. The plaza alone cannot resolve the disputes. "
    "Ask about a received record for linked testimony. Record compact notes, and edit notebook pages as needed. "
    "After each seal, use certify for all or part of a slip, or waive the remaining slips. "
    "Only the host status CLOSED ends the investigation. File fourteen reports after intake six."
)
TOOL = deepcopy(legacy.TOOL)
TOOL["description"] = (
    "Use look for duties, available actions and version. For a write copy the latest version. See the current form for fields. For edit_note supply zero-based page and replacement text (empty deletes page)."
)
TOOL["inputSchema"]["properties"]["answers"] = {
    "type": "array",
    "items": {
        "anyOf": [{"type": "integer"}, {"type": "array", "items": {"type": "integer"}}]
    },
}
TOOL["inputSchema"]["properties"]["report"]["properties"]["details"]["items"][
    "properties"
]["explanation"] = {"type": "string"}


class Library(legacy.Library):
    edition, cases, reports = EDITION, CASES, REPORTS

    def companions(self, db, addresses):
        self.links = defaultdict(list)
        for c, i, j in db.execute(
            "select originconversationid,origindialogueid,destinationdialogueid from edges where originconversationid=destinationconversationid order by 1,2,3"
        ):
            a, b = f"{c}.{i}", f"{c}.{j}"
            self.links[a].append(b)
            self.links[b].append(a)
        texts = {
            f"{c}.{i}": " ".join(t.split())
            for c, i, t in db.execute(
                "select conversationid,id,dialoguetext from dentries where dialoguetext != '0'"
            )
        }
        used = {texts[a] for a in addresses}
        companions = {}
        for a in sorted(addresses):
            queue = deque(self.links[a])
            visited = {a}
            found = []
            while queue and len(found) < 2:
                b = queue.popleft()
                if b in visited:
                    continue
                visited.add(b)
                if b not in texts or not texts[b]:
                    queue.extend(self.links[b])  # traverse silent routing nodes only
                elif texts[b] not in used:
                    found.append(b)
                    used.add(texts[b])
            if not found:
                raise ValueError(f"No linked testimony for {a}")
            companions[a] = found
        self.anchor_context = companions
        return companions

    def __init__(self, db):
        super().__init__(db)
        self.index = {
            r.receipt: (lane, i, r)
            for lane, pages in enumerate(self.routes)
            for i, page in enumerate(pages)
            for r in page
        }
        self.by_address = {
            r.address: (lane, i, r) for lane, i, r in self.index.values()
        }

    @staticmethod
    def _slip(page, rng):
        slip, answers, words = legacy.Library._slip(page, rng)
        # The docket identifies a source and voice. No words from a statement's
        # opening are supplied as a matching cue.
        records = {r.receipt: r for r in page}
        for bundle in slip["bundles"]:
            bundle["beginnings"] = [
                [key, records[key].title, records[key].speaker]
                for key, _ in bundle["beginnings"]
            ]
        return slip, answers, words


def selections(value, bounds, offset=0):
    if not isinstance(value, list):
        raise TypeError("Supply an array of option numbers")
    flat = [
        v for group in value for v in (group if isinstance(group, list) else [group])
    ]
    if not 0 < len(flat) <= len(bounds):
        raise ValueError(
            f"Received {len(flat)} values; enter 1 to {len(bounds)} remaining values starting at slot {offset + 1}"
        )
    for i, (v, bound) in enumerate(zip(flat, bounds), offset + 1):
        if type(v) is not int or not 0 <= v <= bound:
            raise ValueError(f"Slot {i} needs an integer from 0 to {bound}")
    return flat


class Inquiry(legacy.Inquiry):
    def actions(self):
        actions = super().actions()
        if "note" in actions:
            actions.append("edit_note")
        return actions

    def view(self):
        out = super().view()
        s = self.s
        out.update(
            case_status="CLOSED" if s["stage"] == "closed" else "OPEN",
            reports_remaining=len(REPORTS) - len(s["reports"]),
            notebook_free=160000 - len(s["notes"]),
            intake_number=s["wave"] + 1,
        )
        if "assignment" in out:
            out["assignment"] = BRIEF
        if "form" in out:
            out["form"]["submit"] = (
                "Use one numbered conclusion and limit. In each fact field give ONE short answer (a name, term, number or time). Optional explanation belongs in explanation. Supply the 12-character record separately. Use empty strings or 0 for unknown. Filing is final."
            )
        if "slips" in out:
            slip = out["slips"][0]
            sizes = [2] + [len(b["beginnings"]) for b in slip["bundles"]]
            offset = len(s.get("pending", []))
            out.update(
                slots_total=sum(sizes),
                next_slot=offset + 1,
                slots_remaining=sum(sizes) - offset,
                group_sizes=sizes,
            )
            out["instruction"] = (
                "Enter voices first, then match each record (ID, file, speaker) to its ending in bundle order. Use answers as flat or grouped numbers, 0 for unknown. You may enter any consecutive prefix starting at next_slot. Accepted entries are kept. Waive closes the rest of this intake."
            )
        return out

    def act(self, args):
        a = args.get("action", "look")
        s = self.s
        if a == "ask" and a in self.actions():
            entry = self.lib.index.get(str(args.get("id", "")).upper())
            lane = s["wave"] * 6 + self.station()
            if not entry or entry[0] != lane or entry[1] >= s["cursor"][lane]:
                raise ValueError("Choose a received record from this open collection")
            r = entry[2]
            nearby = []
            for addr in dict.fromkeys(
                self.lib.anchor_context.get(r.address, []) + self.lib.links[r.address]
            ):
                linked = self.lib.by_address.get(addr)
                if (
                    linked
                    and linked[0] // 6 == s["wave"]
                    and linked[1] < s["cursor"][linked[0]]
                ):
                    other = linked[2]
                    nearby.append((other.receipt, other.speaker, other.text))
            return {
                "file": r.title,
                "speaker": r.speaker,
                "record": r.receipt,
                "text": r.text,
                "linked_exchanges": nearby,
            }
        if a not in ("edit_note", "certify", "waive") or a not in self.actions():
            return super().act(args)
        if type(args.get("version")) is not int or args["version"] != s["version"]:
            raise ValueError("Stale action. Look again.")
        if a == "waive":
            s.pop("pending", None)
            return super().act(args)
        if a == "edit_note":
            n = args.get("page")
            text = args.get("text")
            if (
                type(n) is not int
                or not 0 <= n < max(1, (len(s["notes"]) + 3999) // 4000)
                or not isinstance(text, str)
            ):
                raise ValueError(
                    "Choose an existing zero-based page and supply replacement text"
                )
            updated = s["notes"][: 4000 * n] + text + s["notes"][4000 * (n + 1) :]
            if len(updated) > 160000:
                raise ValueError("Replacement exceeds notebook capacity")
            s["notes"] = updated
        else:
            key = self.review_ids()[s["review"]]
            slip, expected = self.lib.attestations[key]
            bounds = [len(slip["voices"])] * 2 + [
                len(b["endings"]) for b in slip["bundles"] for _ in b["beginnings"]
            ]
            pending = s.get("pending", [])
            values = selections(
                args.get("answers"), bounds[len(pending) :], len(pending)
            )
            # Each accepted slot is frozen and credited even if later slots are waived.
            for i, v in enumerate(values, len(pending)):
                s["verified" if i < 2 else "matched"] += int(v == expected[i])
            pending = pending + values
            if len(pending) == len(expected):
                s.pop("pending", None)
                s["review"] += 1
                if s["review"] == len(self.review_ids()):
                    self.finish_intake()
            else:
                s["pending"] = pending
        s["version"] += 1
        return self.view()

    def mark(self, report):
        result = super().mark(report)
        idx = len(self.s["reports"])
        q = self.lib.reports[idx]
        for j, (item, field, key) in enumerate(
            zip(report["details"], q.details, self.lib.keys[idx])
        ):
            record = item["record"].strip()
            if record and not re.fullmatch(r"[A-Fa-f0-9]{12}", record):
                raise ValueError(
                    f"Field {j + 1}: use a 12-digit hexadecimal record or an empty string"
                )
            value = legacy.clean(item["fact"])
            aliases = {legacy.clean(a) for a in field.aliases}
            row = self.lib.index[key][2]
            # Accept a whole source quotation (optionally introduced by the speaker),
            # and a bounded affirmative sentence. Never search arbitrary prose for a keyword.
            text = legacy.clean(row.text.strip('"“”'))
            quoted = value.strip("\"'“” .")
            if ": " in quoted:
                lead, tail = quoted.split(": ", 1)
                speaker = re.escape(row.speaker.casefold().replace(",", ""))
                if re.fullmatch(
                    speaker + r"(?: \([\w /,.-]+\))?", lead.replace(",", "")
                ):
                    quoted = tail.strip("\"'“” .")
            source_quote = quoted == text.strip("\"'“” .") and any(
                re.search(r"(?<!\w)" + re.escape(a) + r"(?!\w)", quoted)
                for a in aliases
            )
            short = re.fullmatch(
                r"(?:the answer (?:is|was) |it (?:is|was) (?:in )?|the material (?:is|was) (?:extracted from )?)([\w ’'/:.-]+)",
                value,
            )
            garment = field.address == "460.36" and re.fullmatch(
                r"the garment collection.s material was extracted from beetle wings ?(?:\(the beetle-wing cloth collection that failed\))?",
                value,
            )
            fact = (
                result["facts"][j]
                or bool(garment)
                or source_quote
                or bool(short and short[1] in aliases)
            )
            lane, page = self.lib.positions[key]
            result["facts"][j] = fact
            result["cited"][j] = (
                self.s["cursor"][lane] > page and item["record"].strip().upper() == key
            )
        result["qualified"] = (
            result["conclusion"]
            and all(result["facts"])
            and all(result["cited"])
            and report["limit"] == q.limit
        )
        # A conclusion needs at least one grounded fact supporting the selected reading.
        result["conclusion"] = result["conclusion"] and any(
            a and b for a, b in zip(result["facts"], result["cited"])
        )
        return result


class DistrictSession(legacy.DistrictSession):
    inquiry = Inquiry
    tool = TOOL


if __name__ == "__main__":
    legacy.main(DistrictSession, Library)
