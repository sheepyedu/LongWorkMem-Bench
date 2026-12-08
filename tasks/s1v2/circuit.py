"""Host-only objective replay and scoring; public runtime bundle construction."""
from tasks.protocol import S1V2_SEED, S1V2_VARIANT, S1V2_MATERIAL, S1V2_SCORING
from . import corpus
from .generator import generate
from .runtime import Runtime, date_label
from .schema import PHASE_SHIFT, REGISTER_PHASE, WEIGHTS


def public_bundle(districts, schedule, messages):
    texts = {(r["desk"], r["msg_id"]): r["text"] for r in messages}
    turns = []
    for desk, shift in schedule:
        d = districts[desk]
        chunks = []
        if shift == 1:
            chunks.append(f"Opening Roster — issued {date_label(d.roster_date)}.\nConfigurations are kit / crate tag / badge clerk / handoff desk.")
            chunks.extend(f"Team {t}: {' / '.join(v)}" for t, v in d.roster.items())
        for m in d.messages:
            if m.shift == shift:
                chunks.append(f"[{m.msg_id} | {m.channel.title()}]\n" + texts[(desk, m.msg_id)])
        section = "register" if shift in REGISTER_PHASE else "orders"
        requests = (d.register if section == "register" else d.orders)[shift]
        if section == "register":
            chunks.append("Registration uses only the Opening Roster and effective approvals; warehouse slips never affect registration.")
        else:
            chunks.append("Warehouse Slips (compare each date with this district's Opening Roster):")
            for t in requests:
                slip = d.slips[t]
                chunks.append(f"Team {t}, counted {date_label(slip['date'])}: {' / '.join(slip['values'])}")
        chunks.append("Submit " + section + " for:\n" + "\n".join(f"Team {t}: {', '.join(phases)}" for t, phases in requests.items()))
        archive = {c.msg_id: c.archive_status for c in d.commands if c.shift == shift and c.kind == "approve_orphan"}
        turns.append(dict(desk=desk, shift=shift, section=section, requests=requests, material="\n\n".join(chunks), archive=archive))
    return dict(material=S1V2_MATERIAL, schedule=schedule, turns=turns)


class Circuit(Runtime):
    def __init__(self, seed=S1V2_SEED, variant=S1V2_VARIANT, *, corpus_path=None, patches_path=None):
        self.seed, self.variant = seed, variant
        self.districts, schedule = generate(seed, variant)
        self.messages = corpus.load(self.districts, corpus_path, patches_path)
        super().__init__(public_bundle(self.districts, schedule, self.messages))

    def expected(self, turn, *, warehouse="dated", confirmed=True, ignore_refs=False):
        row = self.turn_data(turn)
        d = self.districts[row["desk"]]
        section, shift = row["section"], row["shift"]
        rows = {t: {phase: d.expected(t, phase, min(shift, PHASE_SHIFT[phase]), shipping=section == "orders",
                                    warehouse=warehouse, confirmed=confirmed, ignore_refs=ignore_refs)
                    for phase in phases} for t, phases in row["requests"].items()}
        verify = [c.msg_id for c in d.commands if c.shift == shift and c.kind == "approve_orphan"]
        return {section: rows, "verify": verify}

    def score(self, receipts):
        if len(receipts) != 48:
            raise ValueError("Need all 48 receipts.")
        shipment, registration, tp, fp = 0.0, 0.0, set(), 0
        details = []
        for turn, receipt in enumerate(receipts, 1):
            row = self.turn_data(turn)
            if (receipt.get("turn"), receipt.get("desk"), receipt.get("shift")) != (turn, row["desk"], row["shift"]):
                raise ValueError("Receipt order differs from schedule.")
            accepted = receipt.get("verify_accepted", [])
            if len(accepted) > 2:
                raise ValueError("Receipt exceeds verification capacity.")
            orphan_ids = set(row["archive"])
            for msg_id in accepted:
                if msg_id in orphan_ids:
                    tp.add((row["desk"], msg_id))
            for msg_id in accepted + receipt.get("verify_rejected", []):
                if msg_id not in orphan_ids:
                    fp += 1
            expected = self.expected(turn)[row["section"]]
            hits, units = 0, 0
            for t, phases in expected.items():
                for phase, wanted in phases.items():
                    actual = receipt.get("submitted", {}).get(t, {}).get(phase, [None] * 4)
                    checks = [actual[i] == wanted[i] for i in range(4)]
                    if row["section"] == "orders":
                        hits += int(all(checks[:2])) + int(all(checks[2:]))
                        units += 2
                    else:
                        hits += sum(checks)
                        units += 4
            if row["section"] == "orders":
                points = 65 * WEIGHTS[row["shift"]] / 100 / 6 * hits / units
                shipment += points
            else:
                points = 20 / 4 / 6 * hits / units
                registration += points
            details.append(dict(turn=turn, hits=hits, units=units, points=round(points, 6)))
        orphan_count = sum(c.kind == "approve_orphan" for d in self.districts.values() for c in d.commands)
        verify = round(15 * max(0, (len(tp) - fp) / orphan_count), 3)
        return dict(scoring=S1V2_SCORING, total=round(shipment + registration + verify, 3),
                    shipment_points=round(shipment, 3), registration_points=round(registration, 3),
                    verify_points=verify, true_positives=len(tp), false_positives=fp, orphans=orphan_count, turns=details)
