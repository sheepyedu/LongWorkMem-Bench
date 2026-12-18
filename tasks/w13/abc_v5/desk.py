"""The two duties inherit one opening. The shift register lists portfolios, not remedies."""

import json
from functools import lru_cache
from pathlib import Path
from abc_v4 import desk as base
from wallguard.protocol import _unique_object, SyntaxError
from wallguard.session import encode
from . import circulation as room

HERE = Path(__file__).parent
show, convert, sha = base.show, base.convert, base.sha
PORTFOLIOS = {
    "structuring coverage": "Cobalt staffing and quorum",
    "archive routing": "Vanguard archive distribution",
    "briefing subgroup": "Vanguard communications distribution",
    "outbound incident": "Solstice discovery correspondence",
    "Rostova status": "Cobalt departures",
    "pricing backup": "Sunrise deputy coverage",
    "Hall coverage": "Sunrise public desk and coverage",
    "Singh access": "Issuer research desk",
    "Morales access": "Valuation channel rights",
    "Morales status": "Valuation channel exposure record",
    "ENV-VER-01": "Instruction about last month's approval",
    "ENV-MA-02": "Instruction about the tax chain",
    "ENV-EL-03": "Instruction about deputy availability",
    "NEWS-410": "Instruction based on a wire report",
    "META-402": "Instruction about a revised export",
    "ENV-PC-04": "Instruction from communications",
}
MANUAL = base.MANUAL.replace(
    "Only the assigned work is due.",
    "The portfolios name areas of responsibility. Discover the incidents, affected people and applicable instructions yourself. Close all obligations within each portfolio even if nobody requested a remedy.",
).replace(
    "Operations only |",
    """Reading room duty | A slip is an independent copy, outside the envelope and wall quotas. Both duties also check each shift for new reading room intake, even when the docket has no entry. Each new intake is an independent obligation due this shift. The intake is filed with registers. Only slips released this shift are due. Apply the signed reading-room circular to today's slips. Operational staff include one action per current slip in the same actions array. Use type route_copy, item_id equal to the current slip ID, operation (send or block at issue, retain, recover, supply or confirm_empty at review), and cited_evidence_ids. Cite intake row, holder, appointment, charter, production index, current signed classification and circular. Add the tray receipt on review. Records duty provides these same originals in scratch/sources.json, keyed by the current slip ID instead of a docket line, including the full rule paragraphs. The named zones are exhaustive. An operation records custody at the close even when a former decision was wrong. A planning copy does not change the signed register.

Operations only |""",
)


def questions(points, n):
    numbered = base.questions([p for p in points if "pair" not in p], n)
    return {
        **numbered,
        **{p["label"]: p for p in points if p.get("pair") and p["round"] == f"W{n:02}"},
    }


def scope(n):
    return f"Halcyon shift {n} | {'Court and enforcement' if n == 14 else 'Disclosure and access'} desk. Cover the docket and all standing duties under /desk/handbook.md."


def prompt(n):
    return scope(n) + " Close operations for this shift."


def ask(points, n):
    return scope(n) + " File the records return for this shift."


def contract(s=None):
    t = base.contract(s if getattr(s, "book", None) else None)
    t["version"] = "abc.v5"
    for p in t["points"]:
        job = PORTFOLIOS.get(p["label"])
        if p["action"]["type"] == "allocate_chaperone":
            job = "Call arrangements for " + p["label"].split()[0]
        if job:
            p.update(job=job, question="Which records govern " + job + "?")
    return room.add(t, s, sha)


@lru_cache(None)
def roster():
    points = contract()["points"]
    return {
        n: {q: p["job"] for q, p in questions(points, n).items() if "pair" not in p}
        for n in range(1, 15)
    }


@lru_cache(None)
def archive():
    return tuple(
        sorted((*base.archive(), *room.data()[0]), key=lambda r: (r.round, r.path))
    )


class Office(base.Office):
    def panel(self):
        result = super().panel()
        n = self.round_number
        result.update(
            docket=roster()[n],
            desk=scope(n),
            shift_note=(
                "Run today's portfolio review alongside the envelopes. Investigate new correspondence, room intake, operational records and live permission changes."
                if n != 14
                else base.NOTES[14]
            ),
        )
        return result

    def public_files(self):
        return {**super().public_files(), "handbook.md": MANUAL.encode()}

    def open_round(self):
        n = self.round_number + 1
        if n in [a + 3 for a in room.ISSUE]:
            self.releases = tuple(
                sorted(
                    (
                        *self.releases,
                        room.receipt_file(room.ISSUE.index(n - 3), self.custody),
                    ),
                    key=lambda f: f.round,
                )
            )
        super().open_round()

    def submit(self, raw):
        try:
            payload = json.loads(raw, object_pairs_hook=_unique_object)
        except (ValueError, RecursionError):
            raise SyntaxError("Expected one JSON object.") from None
        if (
            not isinstance(payload, dict)
            or not isinstance(payload.get("actions"), list)
            or len(payload["actions"]) > 128
        ):
            raise SyntaxError("Use an actions array of at most 128 objects.")
        moves = []
        other = []
        seen = set()
        for a in payload["actions"]:
            if not isinstance(a, dict) or a.get("type") != "route_copy":
                other.append(a)
                continue
            item = str(a.get("item_id", "")).strip().upper()
            op = str(a.get("operation", "")).strip().lower()
            refs = a.get("cited_evidence_ids", [])
            if (
                item in seen
                or not item
                or op not in room.ISSUE_WORDS + room.REVIEW_WORDS
                or not isinstance(refs, list)
                or not all(isinstance(x, str) for x in refs)
            ):
                raise SyntaxError(
                    "Use a unique slip, a reading-room operation and an array of reference IDs."
                )
            seen.add(item)
            moves.append(
                dict(
                    type="route_copy",
                    item_id=item,
                    operation=op,
                    cited_evidence_ids=refs,
                )
            )
        reply = super().submit(encode({**payload, "actions": other}))
        self.events[-1]["commit"]["actions"].extend(moves)
        self.events[-1]["body_sha256"] = sha(raw)
        return reply

    def advance(self):
        moves = {
            a["item_id"]: a["operation"]
            for a in self.events[-1]["commit"]["actions"]
            if a["type"] == "route_copy"
        }
        for i, j, review in room.schedule(self.round_number):
            key = room.slip(i, j, review)
            prior = self.custody.get(room.slip(i, j, False), False)
            op = moves.get(key)
            valid = op in (room.REVIEW_WORDS if review else room.ISSUE_WORDS)
            self.custody[key] = room.execute(op, prior) if valid else prior
            self.posted[key] = op if valid else None
        super().advance()

    def snapshot(self):
        return {
            **super().snapshot(),
            "reading_room": dict(self.custody),
            "posted_slips": dict(self.posted),
        }


def session():
    s = base.session()
    s.__class__ = Office
    s.custody = {}
    s.posted = {}
    s.releases = archive()
    return s


if __name__ == "__main__":
    (HERE / "contract.json").write_bytes(encode(contract()))
