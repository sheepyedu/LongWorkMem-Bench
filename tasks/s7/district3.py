"""Sealed witness review: disjoint records, addressable answers and host diagnostics."""

from copy import deepcopy
from dataclasses import replace

from tasks.protocol import S7_DISTRICT_SEALED_EDITION as EDITION

from . import district as base
from . import district2 as prev
from .district_review import EXTRA


def revised(field):
    if field == prev.CASES[7].details[1]:
        return replace(
            field,
            prompt="What financial condition did the witness say the atelier entered before finishing the collection?",
            aliases=field.aliases + ("insolvency", "insolvent", "went into bankruptcy"),
        )
    return replace(field, aliases=field.aliases + tuple(sorted(EXTRA.get(field, ()))))


REPORTS = tuple(
    replace(q, details=tuple(revised(f) for f in q.details)) for q in prev.REPORTS
)
CASES = REPORTS[:12]
BRIEF = (
    prev.BRIEF
    + " Submit one changing action at a time using the returned version. In sealed review, answer by printed slot or send a consecutive prefix. Choose skip_slip to move to the next slip. Only look, notes and the currently offered actions are available."
)
TOOL = deepcopy(prev.TOOL)
TOOL["inputSchema"]["properties"]["entries"] = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {"slot": {"type": "integer"}, "choice": {"type": "integer"}},
        "required": ["slot", "choice"],
        "additionalProperties": False,
    },
}


class Library(prev.Library):
    edition, cases, reports = EDITION, CASES, REPORTS

    @staticmethod
    def _slip(page, rng):
        slip, key, words = prev.Library._slip(page, rng)
        targets = set(slip["records"])
        rows = {r.receipt: r for r in page}
        selected = key[:2]
        bundles = []
        offset = 2
        for bundle in slip["bundles"]:
            keep = []
            for item in bundle["beginnings"]:
                if item[0] in targets:
                    words -= rows[item[0]].words
                else:
                    keep.append(item)
                    selected.append(key[offset])
                offset += 1
            if keep:
                bundles.append({**bundle, "beginnings": keep})
        slip["bundles"] = bundles
        return slip, selected, words


class Inquiry(prev.Inquiry):
    def actions(self):
        actions = super().actions()
        if "certify" in actions:
            actions.append("skip_slip")
        return actions

    def view(self):
        out = super().view()
        if "assignment" in out:
            out["assignment"] = BRIEF
        if "seal_notice" in out:
            out["unread_before_sealing"] = sum(
                x["leaves_available"] - x["leaves_seen"]
                for x in out["historical_collections"]
            )
        if "slips" in out:
            slip = out["slips"][0]
            done = self.s.get("answered_slots", [])
            total = out["slots_total"]
            remaining = [i for i in range(1, total + 1) if i not in done]
            out.update(
                slots_remaining=len(remaining),
                next_slot=remaining[0],
                remaining_slots=remaining,
            )
            # Slot numbers stay fixed after partial filings.
            idx = 2
            bundles = []
            for b in slip["bundles"]:
                items = [
                    [idx + j, *entry] for j, entry in enumerate(b["beginnings"], 1)
                ]
                bundles.append({"records": items, "endings": b["endings"]})
                idx += len(items)
            out["slips"] = [{**slip, "bundles": bundles}]
            out["instruction"] = (
                "Slots 1 and 2 identify the two speakers. Other rows show slot, record ID, file, speaker. Choose a numbered ending in that row's bundle. Send entries [{slot,choice}] in any order, or answers as consecutive values for remaining slots. 0 means unknown. skip_slip closes this page; waive closes this intake's reviews."
            )
        return out

    def _advance(self):
        self.s.pop("answered_slots", None)
        self.s["review"] += 1
        if self.s["review"] == len(self.review_ids()):
            self.finish_intake()

    def act(self, args):
        action = args.get("action", "look")
        s = self.s
        if (
            action == "waive"
            and action in self.actions()
            and type(args.get("version")) is int
            and args["version"] == s["version"]
        ):
            s.pop("answered_slots", None)
        if action not in ("skip_slip", "certify") or action not in self.actions():
            out = super().act(args)
            if action == "ask" and not out["linked_exchanges"]:
                row = self.lib.index[out["record"]][2]
                linked = any(
                    a in self.lib.by_address
                    and self.lib.by_address[a][2].receipt != row.receipt
                    for a in self.lib.links[row.address]
                )
                out["context_status"] = (
                    "Related records are outside the testimony currently open to you."
                    if linked
                    else "This archive contains no additional linked statement for this record."
                )
            return out
        if type(args.get("version")) is not int or args["version"] != s["version"]:
            raise ValueError("Stale action. Look again.")
        if action == "skip_slip":
            self._advance()
        else:
            slip, key = self.lib.attestations[self.review_ids()[s["review"]]]
            bounds = [len(slip["voices"])] * 2 + [
                len(b["endings"]) for b in slip["bundles"] for _ in b["beginnings"]
            ]
            done = set(s.get("answered_slots", []))
            remaining = [i for i in range(1, len(key) + 1) if i not in done]
            if "entries" in args:
                entries = args["entries"]
                if "answers" in args or not isinstance(entries, list) or not entries:
                    raise ValueError("Supply entries or answers, one at a time")
                pairs = []
                for entry in entries:
                    if not isinstance(entry, dict):
                        raise ValueError("Each entry needs slot and choice")
                    pairs.append((entry.get("slot"), entry.get("choice")))
            else:
                values = prev.selections(
                    args.get("answers"),
                    [len(slip["voices"]) + len(key)] * len(remaining),
                )
                pairs = list(zip(remaining, values))
            for i, v in pairs:
                if type(i) is not int or i not in remaining or i in done:
                    raise ValueError(f"Choose an unsubmitted slot from {remaining}")
                if type(v) is not int or not 0 <= v <= bounds[i - 1]:
                    raise ValueError(f"Slot {i} needs 0 through {bounds[i - 1]}")
                done.add(i)
            for i, v in pairs:
                counter = "verified" if i <= 2 else "matched"
                if v == key[i - 1]:
                    s[counter] += 1
                elif v:
                    penalty = counter + "_penalty"
                    s[penalty] = s.get(penalty, 0) + 1 / (bounds[i - 1] - 1)
            if len(done) == len(key):
                self._advance()
            else:
                s["answered_slots"] = sorted(done)
        s["version"] += 1
        return self.view()

    def metrics(self):
        m = super().metrics()
        for name, counter, total, weight in (
            ("attribution_points", "verified", self.lib.required_pages * 2, 5),
            ("reconstruction_points", "matched", self.lib.sample_records, 15),
        ):
            m[name] = (
                weight
                * max(0, self.s[counter] - self.s.get(counter + "_penalty", 0))
                / total
            )
        if m["complete"]:
            m["score"] = round(
                sum(
                    m[k]
                    for k in (
                        "case_points",
                        "hearing_points",
                        "attribution_points",
                        "reconstruction_points",
                    )
                ),
                4,
            )
        seen = lambda k: (
            self.s["cursor"][self.lib.positions[k][0]] > self.lib.positions[k][1]
        )
        m["case_exhibits_delivered"] = sum(map(seen, self.lib.positions))
        m["seen_filing_slots"] = sum(
            sum(map(seen, ks)) for ks in self.lib.keys[: len(m["reports"])]
        )
        m["matching_citations"] = sum(sum(r["cited"]) for r in m["reports"])
        return m


class DistrictSession(prev.DistrictSession):
    inquiry = Inquiry
    tool = TOOL


if __name__ == "__main__":
    base.main(DistrictSession, Library)
