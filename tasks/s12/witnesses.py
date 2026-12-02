"""Choose released comparative depositions that distinguish nearby statutory readings."""

from dataclasses import replace
from functools import lru_cache
from random import Random

from .calendar import Sitting
from .cards import PACK
from .dockets import exhibition
from .rules_dsl import Record, apply, enacted, rule


@lru_cache(maxsize=1024)
def comparisons(epoch, seed):
    s = Sitting.at(epoch)
    law = enacted(epoch)
    # These propositions require dated witnesses, especially refusal ages six
    # through ten, admissions at the signed boundary and priority restoration.
    alternatives = [
        replace(law, **{k: v})
        for k, vs in (
            ("cool_window", (6, 10)),
            ("bound", (1, 3)),
            ("flip_length", (1, 2, 4)),
            ("dark_phase", (0, 1, 2)),
            ("positive", (("Sun", "Iron"), ("Sun", "Thorn"))),
            ("tax_seat", (1, 3)),
            ("mirror_lag", (1, 2, 4)),
        )
        for v in vs
        if getattr(law, k) != v
    ]
    rng = Random(seed * 2039 + epoch)
    selected = []
    for trial in range(200):
        if not alternatives:
            break
        seq, real = exhibition(s, rng, rng.randint(14, 32))
        worlds = []
        for alt in alternatives:
            r = Record()
            for c, tag in seq:
                apply(s, r, c, r.turn % 5, tag, alt)
            worlds.append(r)
        best = None
        # In an alternative hearing the visible prefix is already a witness
        # if its findings differ. Count final-query contrasts independently.
        candidates = rng.sample(PACK, 20)
        for c in candidates:
            ref = rule(s, real, c, real.turn % 5, law)
            tag = ref.tag
            truth = ref.verdict(tag)
            hit = [
                a
                for a, r in zip(alternatives, worlds)
                if rule(s, r, c, r.turn % 5, a).verdict(tag) != truth
            ]
            if hit and (best is None or len(hit) > len(best[0])):
                best = hit, c, tag
        if best:
            hit, c, tag = best
            selected.append((*seq, (c, tag)))
            alternatives = [a for a in alternatives if a not in hit]
    return tuple(selected)


def compact_deposition(s, sequence):
    r = Record()
    law = enacted(s.epoch)
    rows = []
    for c, tag in sequence:
        v = apply(s, r, c, r.turn % 5, tag, law)
        code = {"accept": "A", "reject_card": "R", "penalty_protocol": "P"}[v]
        ink = {"none": "n", "tax": "t", "salute": "s", "mirror": "m", "reverse": "r"}[
            tag
        ]
        block = ""
        if r.turn % 6 == 0 and r.audits[-1] is not None:
            block = "+" if r.audits[-1] else "-"
        rows.append(f"{c.id}/{ink}/{code}{block}")
    return "Sealed deposition (fresh registers): " + " ".join(rows)


@lru_cache(maxsize=24)
def lunar_exhibits(epoch):
    """Issue one independent boundary finding in each observable moon phase."""
    from .rules_dsl import signed

    s, law = Sitting.at(epoch), enacted(epoch)
    if not s.upper and not s.joint:
        return ()
    rng = Random(75133091 + epoch)
    answers = {}
    for _ in range(8000):
        seq, r = exhibition(s, rng, rng.randrange(12, 36))
        phase = s.phase(r.turn)
        if phase in answers or not (s.upper != (s.joint and r.flip > 0)):
            continue
        tight = epoch >= 14 and r.previous_failure and len(r.cycle_cards) < 3
        bound = 1 if tight else law.bound
        for card in rng.sample(PACK, len(PACK)):
            delta = signed(card, law)
            if card.seal != "Double" or abs(r.balance + delta) <= bound:
                continue
            otherwise = rule(s, replace(r, balance=-delta), card, r.turn % 5, law)
            if otherwise.face:
                answers[phase] = compact_deposition(s, (*seq, (card, otherwise.tag)))
                break
        if len(answers) == 4:
            return tuple(answers[i] for i in range(4))
    raise RuntimeError(f"Missing independently reachable lunar boundary in E{epoch:02}")


@lru_cache(maxsize=8)
def jurisdiction_exhibits(epoch):
    """Challenge both single-court reset readings in the joint jurisdiction."""
    if epoch < 17:
        return ()
    from .public_inference import FREEZE, features, cooled

    s, law = Sitting.at(epoch), enacted(epoch)
    rng = Random(9357173 + epoch)
    resets = ("prime-double", "heavy-twelve", "queen")
    models = set(FREEZE) | {
        ((a, b), n) for a in resets for b in resets if a != b for n in (6, 8, 10)
    }
    models.remove((("heavy-twelve", "prime-double"), 8))
    possible = {True: set(models), False: set(models)}
    exhibits = []
    for _ in range(3500):
        if not any(possible.values()):
            break
        seq, reg = exhibition(s, rng, rng.randint(14, 38))
        alpha = s.upper != bool(reg.flip)
        if not possible[alpha]:
            continue
        public = []
        board = Record()
        for c, tag in seq:
            t = board.turn
            verdict = apply(s, board, c, t % 5, tag, law)
            public.append(
                {
                    "turn": t,
                    "card": c.id,
                    "tag": tag,
                    "verdict": verdict,
                    "cycle": board.audits[-1] if board.turn % 6 == 0 else None,
                }
            )
        # Only a difference at an admitted, otherwise lawful face distinguishes
        # the two readings. Branch findings share the pre-play register.
        trial = replace(reg, rejected=[])
        query = {"turn": reg.turn, "card": PACK[0].id, "tag": "none", "verdict": None}
        f = features(epoch, public, query)[0][-1]
        best = None
        visited = set()
        for c in rng.sample(PACK, len(PACK)):
            pair = (c.house, c.weight)
            if pair in visited or not rule(s, trial, c, reg.turn % 5, law).face:
                continue
            visited.add(pair)
            f.card = c
            actual = pair in reg.cooldown(8)
            excluded = {
                z for z in possible[alpha] if cooled(f, z, ("Double", 3)) != actual
            }
            if excluded and (best is None or len(excluded) > len(best[0])):
                best = excluded, c
        if best:
            excluded, c = best
            exhibits.append(compact_deposition(s, (*seq, (c, "none"))))
            possible[alpha] -= excluded
    return tuple(exhibits)


@lru_cache(maxsize=4096)
def panel_comparisons(s, seed, index):
    rng = Random(seed * 4219 + s.epoch * 239 + index)
    exhibits = []
    law = enacted(s.epoch)
    for phase in range(4):
        best = None
        for _ in range(64):
            seq, r = exhibition(s, rng, rng.randint(12, 32))
            if s.phase(r.turn) != phase:
                continue
            value = (
                int(abs(r.balance) >= 2),
                int(r.previous_failure),
                len(r.cooldown(8)),
            )
            if best is None or value > best[0]:
                best = value, seq, r
        if best is None:
            continue
        _, seq, r = best
        cards = rng.sample(PACK, len(PACK))
        if s.upper:
            # Compare admissible Double cards that would breach the ledger in
            # this phase with the other seals. A refusal isolates a sleeping
            # exemption; an accepted counterpart may expose a live exemption.
            from .calendar import admitted
            from .rules_dsl import signed

            cards.sort(
                key=lambda c: (
                    not (
                        c.seal == "Double"
                        and abs(r.balance + signed(c, law)) > law.bound
                        and admitted(s, r.turn, c, r.public_refusals())
                    )
                )
            )
        # Select a mixture of faces, seals, ranks and technical refusals. A
        # branch is independent and never changes the state of another branch.
        witnessed = set()
        probes = []
        for c in cards:
            ruling = rule(s, r, c, r.turn % 5, law)
            key = (ruling.face, c.seal, c.house)
            if key in witnessed:
                continue
            witnessed.add(key)
            tag = rng.choice(("none", "mirror", "tax"))
            v = ruling.verdict(tag)
            probes.append(f"{c.id}/{tag}/{v}")
            if len(probes) == 12:
                break
        exhibits.append(
            compact_deposition(s, seq)
            + "\nIndependent alternatives: "
            + " ".join(probes)
        )
    # Distribute all four phases across the dated folios even when the binding
    # can hold only one or two independent alternative tables.
    start = index % 4
    return exhibits[start:] + exhibits[:start]
