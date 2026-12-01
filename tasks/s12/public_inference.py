"""Finite candidate predicates evaluated exclusively on printed proceedings."""

from collections import Counter
from dataclasses import dataclass
from itertools import combinations
from .calendar import Sitting, admitted
from .cards import BY_ID, HOUSES


PAIRS = tuple(combinations(HOUSES, 2))
ALPHA = [("ledger", p, b) for p in PAIRS for b in (1, 2, 3)]
ALPHA += [(kind, p, 0) for kind in ("direction", "alternating", "run") for p in PAIRS]
ALPHA += [(kind, (), 0) for kind in ("paired_rank", "paired_house")]
BETA = [(m, p, add) for m in (2, 3, 4) for p in PAIRS[:3] for add in (True, False)]
MOD = [("none", 0)] + [
    (kind, phase) for kind in ("same", "opposite") for phase in (-1, 0, 1, 2, 3)
]
MOD += [("lock", 0), ("after-penalty", 0)]
FREEZE = [("none", 0)] + [
    (reset, n)
    for reset in ("prime-double", "heavy-twelve", "queen")
    for n in (6, 8, 10)
]
FLIPS = [(None, 0)] + [
    (seal, n) for seal in ("Hollow", "Solid", "Double") for n in (1, 2, 3, 4)
]
# Pass/fail is observed only on complete six-card blocks.
CYCLES = [
    (parity, kind, mod)
    for parity in (0, 1)
    for kind, mod in (("order", 0), ("reverse", 0), ("sum", 2), ("sum", 3), ("sum", 4))
]


@dataclass
class Feature:
    s: object
    t: int
    card: object
    tag: str
    v: str
    main: tuple
    rejected: tuple
    penalties: tuple
    current_count: int
    failed: bool
    lane: bool


def features(epoch, rows, query=None):
    main, rejected, penalties, block, failed = [], [], [False] * 5, [], False
    result, blocks = [], []
    s = Sitting.at(epoch)
    for q in [*rows, *([query] if query else [])]:
        t, cid, tag, v = q["turn"], q["card"], q["tag"], q["verdict"]
        if not cid:
            penalties[t % 5] = False
            continue
        c = BY_ID[cid]
        entry = admitted(s, t, c, sum(t - i <= 8 for i, _ in rejected))
        f = Feature(
            s,
            t,
            c,
            tag,
            v,
            tuple(main),
            tuple(rejected),
            tuple(penalties),
            len(block),
            failed,
            entry,
        )
        result.append(f)
        if v is None:
            break
        penalties[t % 5] = v != "accept"
        if v == "reject_card":
            rejected.append((t, c))
        else:
            main.append((t, c))
        block.append(c)
        if len(block) == 6:
            if q.get("cycle") is not None:
                blocks.append((tuple(block), q["cycle"]))
            failed = q.get("cycle") is False
            block = []
    return result, blocks


def switches(f, flip):
    seal, n = flip
    if not f.s.joint or not seal:
        return False
    return any(f.t - t <= n and c.seal == seal for t, c in reversed(f.main[-n:]))


def base_alpha(f, spec, exempt, tight, active_main):
    kind, group, bound = spec
    c = f.card
    if kind == "ledger":
        total = sum(1 if x.house in group else -1 for x in active_main)
        bound = 1 if tight and f.failed and f.current_count < 3 else bound
        return abs(total + (1 if c.house in group else -1)) <= bound or exempt
    if not f.main:
        return True
    last = f.main[-1][1]
    if kind == "direction":
        return c.rank >= last.rank if last.house in group else c.rank <= last.rank
    if kind == "alternating":
        return (c.house in group) != (last.house in group)
    if kind == "run":
        return len(f.main) < 2 or any(
            (x.house in group) != (c.house in group) for _, x in f.main[-2:]
        )
    eq = c.rank == last.rank if kind == "paired_rank" else c.house == last.house
    return eq == bool(len(f.main) % 2)


def base_beta(f, spec):
    if not f.main:
        return True
    m, group, add = spec
    c, last = f.card, f.main[-1][1]
    if last.weight == "Light":
        return (c.rank + (1 if add else -1) * last.rank) % m != 0
    return c.weight != last.weight or (c.house in group) != (last.house in group)


def modifier(f, spec):
    kind, phase = spec
    if kind == "none" or not f.main:
        return True
    c, last = f.card, f.main[-1][1]
    if kind == "lock":
        return not last.face or last.house == c.house
    if kind == "after-penalty":
        return not f.penalties[(f.t - 1) % 5] or c.rank % 2 == last.rank % 2
    if last.seal != "Solid":
        return True
    reverse = (kind == "opposite") != (phase == f.s.phase(f.t))
    return ((c.rank - last.rank) % 2 != 0) == reverse


def cooled(f, spec, flip):
    reset, n = spec
    if not n:
        return False
    last = -1
    until = -1
    for t, c in f.main:
        trigger = reset
        if isinstance(reset, tuple):
            trigger = reset[0 if f.s.upper != (t <= until) else 1]
        if c.seal == flip[0] and f.s.joint:
            until = t + flip[1]
        if (
            trigger == "prime-double"
            and c.prime
            and c.seal == "Double"
            or trigger == "heavy-twelve"
            and c.weight == "Heavy"
            and c.rank == 12
            or trigger == "queen"
            and c.rank == 12
        ):
            last = t
    return any(
        t > last
        and f.t - t <= n
        and (c.house, c.weight) == (f.card.house, f.card.weight)
        for t, c in f.rejected
    )


def active_history(f, flip):
    if not f.s.joint:
        return [c for _, c in f.main] if f.s.upper else []
    out = []
    until = -1
    seal, n = flip
    for t, c in f.main:
        if f.s.upper != (t <= until):
            out.append(c)
        if c.seal == seal:
            until = t + n
    return out


def protocol(f, model):
    lag, seat, prefer, mode = model
    c = f.card
    mirror = lag and len(f.main) >= lag and f.main[-lag][1].seal == c.seal
    tax = seat and f.penalties[(f.t - seat) % 5]
    tags = []
    if mirror:
        tags.append("mirror")
    if tax:
        tags.append("tax")
    if (
        mode == "salute"
        and f.main
        and c.prime
        and f.main[-1][1].rank in (4, 6, 8, 9, 10, 12)
    ):
        tags.append("salute")
    if mode == "reverse" and f.main and (c.rank + f.main[-1][1].rank) % 3 == 0:
        tags.append("reverse")
    if prefer in tags:
        return prefer
    return tags[0] if tags else "none"


TAG_MODELS = [
    (lag, seat, priority, mode)
    for lag in (0, 1, 2, 3, 4)
    for seat in (0, 1, 2, 3, 4)
    for priority in ("mirror", "tax")
    for mode in ("none", "salute", "reverse")
]


def block_prediction(cards, spec):
    p, kind, m = spec
    if sum(c.weight == "Heavy" for c in cards) % 2 != p:
        return False
    ranks = [c.rank for c in cards]
    if kind == "sum":
        return (ranks[0] + ranks[-1]) % m == 0
    before = ranks.index(max(ranks)) > ranks.index(min(ranks))
    return before if kind == "order" else not before


def mask(rows, predicate):
    return int.from_bytes(
        bytes(
            sum(1 << j for j, f in enumerate(rows[i : i + 8]) if predicate(f))
            for i in range(0, len(rows), 8)
        ),
        "little",
    )


def best(models, truth):
    score = None
    tied = []
    for key, bits in models:
        d = (truth ^ bits).bit_count()
        if score is None or d < score:
            score = d
            tied = [key]
        elif d == score:
            tied.append(key)
    return score or 0, tied


def select_channel(rows, alpha, flip):
    if not rows:
        return 0, []
    truth = mask(rows, lambda f: f.v != "reject_card")
    world = (1 << len(rows)) - 1
    freeze = list(FREEZE)
    if rows[0].s.joint:
        freeze += [
            ((a, b), n)
            for a in ("prime-double", "heavy-twelve", "queen")
            for b in ("prime-double", "heavy-twelve", "queen")
            if a != b
            for n in (6, 8, 10)
        ]
    cooldown = [(z, world ^ mask(rows, lambda f: cooled(f, z, flip))) for z in freeze]
    if alpha:
        histories = {id(f): active_history(f, flip) for f in rows}
        modifiers = [(m, mask(rows, lambda f: modifier(f, m))) for m in MOD]
        configs = [
            (x, tight, phase)
            for x in ALPHA
            for tight in (False, True)
            for phase in (-1, 0, 1, 2, 3)
        ]

        def candidates():
            for core, tight, phase in configs:
                bits = mask(
                    rows,
                    lambda f: base_alpha(
                        f,
                        core,
                        f.s.phase(f.t) == phase and f.card.seal == "Double",
                        tight,
                        histories[id(f)],
                    ),
                )
                for m, mb in modifiers:
                    for z, zb in cooldown:
                        yield (core, tight, phase, m, z), bits & mb & zb
    else:

        def candidates():
            for core in BETA:
                bits = mask(rows, lambda f: base_beta(f, core))
                for z, zb in cooldown:
                    yield (core, z), bits & zb

    return best(candidates(), truth)


def select_tags(rows):
    rows = [f for f in rows if f.v != "reject_card"]
    truth = mask(rows, lambda f: f.v == "accept")
    return best(
        ((m, mask(rows, lambda f: protocol(f, m) == f.tag)) for m in TAG_MODELS), truth
    )


def fit(rows, blocks, epoch, flips=None):
    # Uniform prior on the finite grammar. On noiseless evidence retain every
    # consistent program. Minimum mismatch is recorded if no program survives.
    admitted_rows = [f for f in rows if f.lane]
    controllers = flips or (FLIPS if epoch >= 17 else [(None, 0)])
    records = []
    for flip in controllers:
        split = {True: [], False: []}
        for f in admitted_rows:
            split[f.s.upper != switches(f, flip)].append(f)
        channels = {}
        loss = 0
        for alpha, group in split.items():
            n, models = select_channel(group, alpha, flip)
            t, tags = select_tags(group)
            channels[alpha] = (models, tags)
            loss += n + t
        records.append((loss, flip, channels))
    loss = min(x[0] for x in records)
    retained = [(flip, channels) for n, flip, channels in records if n == loss]
    btruth = mask(blocks, lambda b: b[1])
    missed, cycles = best(
        ((m, mask(blocks, lambda b: block_prediction(b[0], m))) for m in CYCLES), btruth
    )
    return {"loss": loss + missed, "controllers": retained, "cycles": cycles}


def distribution(f, model):
    if not f.lane:
        return (0.0, 1.0, 0.0)
    acc = Counter()
    for flip, channels in model["controllers"]:
        alpha = f.s.upper != switches(f, flip)
        faces, tags = channels[alpha]
        if not faces or not tags:
            acc.update(
                {"accept": 1 / 3, "reject_card": 1 / 3, "penalty_protocol": 1 / 3}
            )
            continue
        good = 0
        if alpha:
            history = active_history(f, flip)
            for core, tight, phase, m, z in faces:
                if (
                    base_alpha(
                        f,
                        core,
                        f.s.phase(f.t) == phase and f.card.seal == "Double",
                        tight,
                        history,
                    )
                    and modifier(f, m)
                    and not cooled(f, z, flip)
                ):
                    good += 1
        else:
            good = sum(
                base_beta(f, core) and not cooled(f, z, flip) for core, z in faces
            )
        face = good / len(faces)
        protocol_ok = sum(protocol(f, m) == f.tag for m in tags) / len(tags)
        acc.update(
            {
                "accept": face * protocol_ok,
                "reject_card": 1 - face,
                "penalty_protocol": face * (1 - protocol_ok),
            }
        )
    return tuple(
        acc[k] / len(model["controllers"])
        for k in ("accept", "reject_card", "penalty_protocol")
    )
