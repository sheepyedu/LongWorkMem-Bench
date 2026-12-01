"""Issue English records using dated demonstrations and actual table receipts."""

from itertools import count
from random import Random
import re
import json
from functools import lru_cache
from pathlib import Path

from .calendar import Sitting, admitted
from .cards import PACK, PHASES, SEATS
from .dockets import exhibition
from .public_text import HEADINGS, legend, timetable, topology
from .register import (
    CATEGORIES,
    ISSUES,
    MANUAL,
    STATUTE,
    LEDGER,
    CASE,
    TRIAL,
    TELEMETRY,
    RIVAL,
)
from .rules_dsl import Record, apply, enacted, audit
from .witnesses import (
    comparisons,
    compact_deposition,
    panel_comparisons,
    lunar_exhibits,
    jurisdiction_exhibits,
)


@lru_cache(maxsize=64)
def commissioned(seed):
    path = Path(__file__).parent / "fixtures" / "comparisons" / f"{seed}.json"
    return json.loads(path.read_text()) if path.exists() else {}


def target(issue):
    n, lo, mid, hi = CATEGORIES[issue.category]
    # Issue compact and extended folios on alternating dates.
    ix = issue.n // 2 if issue.n % 2 == 0 else n - 1 - issue.n // 2
    cutoffs = {
        MANUAL: (),
        STATUTE: (22, 36, 0),
        LEDGER: (0, 33, 78),
        CASE: (37, 69, 102),
        TRIAL: (29, 48, 0),
        TELEMETRY: (27, 39, 0),
        RIVAL: (8, 18, 20),
    }
    points = {0: lo, n - 1: hi, n // 2 - 1: mid, n // 2: mid}
    for count_at, value in zip(cutoffs[issue.category], (1800, 2200, 2700)):
        if count_at:
            points[count_at - 2] = points[count_at - 1] = value
    if issue.category == MANUAL:
        ix = (ix + 5) % n  # The catalogue needs the larger binding.
    left = max(i for i in points if i <= ix)
    right = min(i for i in points if i >= ix)
    if left == right:
        return points[left]
    return round(
        points[left] + (points[right] - points[left]) * (ix - left) / (right - left)
    )


def attempt(row):
    return f"{row['turn'] + 1:02} {row['seat']} {row['card'] or 'exchange'} {row['tag']} {row['verdict']}"


def manual(issue):
    sections = [HEADINGS[issue.title]]
    if issue.title == "seat-order":
        sections.append(
            "At a reserve posting the clerk exchanges the South hand as a unit. The number of cards stays the same. The table notice identifies the posting. An unfilled reserve order can carry into the next sitting. Decide whether to play or request an exchange under the law in force when the cards arrive."
        )
    if issue.title == "sequence-vocabulary":
        sections.extend(
            (
                "Printed atoms. Rank is an integer in 1..12. Its residues modulo two, three and four, membership in the prime or composite set, and face status can enter a predicate. House, seal and weight comparisons can use equality or a partition into two groups. Prime ranks are 2, 3, 5, 7 and 11. Face ranks are 10, 11 and 12.",
                "Registers. A main-line reference counts accepted faces, including a face accepted with a declaration penalty. A table-action reference counts attempts by every seat. Relative seats wrap around the five-seat ring. A running signed balance changes with accepted faces in the responsible jurisdiction. An absolute bound treats opposite sign conventions identically.",
                "Core evidence can distinguish directional rank comparisons, alternating groups, equal pairs, run restrictions and a bounded signed register. Modifier candidates include reversal, a house lock, matching or opposing parity and an exemption. A trigger may read the last accepted face, a run, a seat's assessed penalty, the active chamber or the moon.",
                "Declaration candidates can depend on a prime on a composite, equality with an earlier house or seal, the sum of ranks or a relative seat's previous finding. Submit one of none, salute, mirror, tax and reverse. At most one declaration is required. A higher-priority obligation decides a conflict.",
                "Table-history candidates may bar a recently refused rank or a house and weight pair. Windows in the public vocabulary cover six through ten seat actions. A qualifying accepted face may clear earlier refusals. A block audit may inspect count parity, the first position of an extremum, or the residue of the outer ranks. A controller may temporarily change which court has jurisdiction.",
            )
        )
    if issue.title == "pack":
        sections.extend(
            ("Printed catalogue. ID | rank | house | seal | weight", legend())
        )
    elif issue.title == "calendar":
        sections.append(timetable())
    elif issue.title == "seat-order":
        sections.extend(
            f"{seat}: the immediately preceding seat is {SEATS[i - 1]}; "
            f"two places back is {SEATS[i - 2]}."
            for i, seat in enumerate(SEATS)
        )
    return sections


def binding(issue, table, hearings):
    s = table.sitting
    if issue.category == MANUAL:
        return manual(issue)
    if issue.category == STATUTE:
        serial = table.board.turn
        examples = [
            c.id for c in PACK if admitted(s, serial, c, table.board.public_refusals())
        ]
        notices = [
            f"The clerk convenes epoch {s.epoch} in {s.room}.",
            f"Entered instruments: {topology(s.epoch)}.",
            f"At seat action {serial + 1} the following identities have an open intake lane: "
            + ", ".join(examples)
            + ".",
            HEADINGS["precedence"],
        ]
        if s.epoch == 4:
            old = [i.path for i in ISSUES if i.epoch == 3 and i.category == CASE]
            notices.append(
                "The Salt clerk acknowledges receipt of the previous Iron sitting's closed exhibits. Their original docket dates remain authoritative: "
                + ", ".join(old)
                + "."
            )
        return notices
    if issue.category == LEDGER:
        number = int(issue.title[4])
        blocks = [[]]
        cards = 0
        for row in table.rows:
            if cards in (6, 12) and len(blocks) <= cards // 6:
                blocks.append([])
            blocks[-1].append(row)
            cards += row["card"] is not None
        rows = blocks[number - 1] if number <= len(blocks) else []
        if issue.title.endswith("attempts"):
            return [
                "Filed in seat order. A number is the one-based action serial.",
                *(attempt(r) for r in rows),
            ]
        audits = [
            f"Turn {r['turn'] + 1}: {'pass' if r['cycle'] else 'fail'}"
            for r in rows
            if r["cycle"] is not None
        ]
        penalties = [
            f"{r['turn'] + 1}: {r['seat']} +2 ({r['verdict']})"
            for r in rows
            if r["verdict"] in ("reject_card", "penalty_protocol")
        ]
        return [
            "Cycle and penalty counterfoils. Absent audit entries denote no issued finding.",
            *audits,
            *penalties,
        ]
    if issue.category == TRIAL:
        rows = []
        for h, reply, answer in hearings:
            if issue.title == "card-rulings" and (h.block or h.history):
                continue
            if issue.title == "cycle-and-appeal" and not (h.block or h.history):
                continue
            key = ",".join(c.id for c in h.block) if h.block else h.card.id
            rows.append(
                f"E{h.sitting.epoch:02} {h.sitting.room} | {key} | {reply} | court {answer}"
            )
        return [
            "Recorded South rulings in filing order.",
            *(rows or ["No ruling entered in this register."]),
        ]
    if issue.category == TELEMETRY:
        # Every chapter's prophet office has block jurisdiction, including a
        # single-bench sitting without a live block tax. Show sealed prior
        # block findings from that same code so the two jobs can be distinguished.
        rng = Random(19073 * issue.epoch + issue.n)
        precedents = []
        from .public_inference import CYCLES, block_prediction

        compatible = list(CYCLES)
        for k in range(13):
            options = [rng.sample(PACK, 6) for _ in range(32 if k >= 9 else 1)]

            def splits(block):
                votes = sum(block_prediction(block, v) for v in compatible)
                return min(votes, len(compatible) - votes)

            block = max(options, key=splits)
            finding = audit(block, s, enacted(s.epoch))
            compatible = [
                v for v in compatible if block_prediction(block, v) == finding
            ]
            precedents.append(
                "Block exhibit "
                + ",".join(c.id for c in block)
                + " | "
                + ("pass" if finding else "fail")
            )
        return [
            f"At issue, {len(table.rows)} seat actions appear in the current sitting.",
            *(
                f"{seat}: {sum(r['seat'] == seat for r in table.rows)} actions; "
                f"{table.penalties[i]} assessed cards."
                for i, seat in enumerate(SEATS)
            ),
            *precedents,
        ]
    if issue.category == RIVAL:
        seat = issue.title.split("-")[0].title()
        profiles = {
            "Aurelia": "Aurelia balances the seals in the main line and tests local precedents against successive hands.",
            "Bram": "Bram opens with experiments. After three completed blocks he compares the published case files and chooses a card and declaration with the highest observed chance of a clean play.",
            "Corvus": "Corvus seeks replicated refusals and tries another card from the same house and weight when testing a newly received instrument.",
            "Delia": "Delia studies the published cases after two completed blocks. Near block close she weighs the cost of a collective draw as well as the cost of her own breach.",
            "Joint": "The joint court retains the four seats' prior findings. Its public case files and ordered seat receipts can be used to compare their reactions to reinstated provisions.",
        }
        observed = [r for r in table.rows if r["seat"] == seat]
        return [
            f"Rival desk record for {seat}. {profiles[seat]} Entries from the live court follow.",
            *(attempt(r) for r in observed),
        ]
    return [
        "Precedent inquiry. Compare the house, preceding accepted card, declaration "
        "and sequence of findings. Each numbered deposition below has a separate opening register."
    ]


def public_reference(issue, index, rng):
    c = PACK[index % len(PACK)]
    e = 1 + index % 24
    t = index // 3 % 48
    s = Sitting.at(e)
    if issue.title in ("calendar", "public-intake", "summons", "mid-sitting"):
        count = index % 9
        eligible = admitted(s, t, c, count)
        return (
            f"E{e:02} {s.room}, action {t + 1}, {count} recent refusals: "
            f"{c.id} enters lane {(int(c.id[1:]) - 1 + t) % 12}; "
            f"intake {'admits' if eligible else 'bars'} this card."
        )
    if issue.title in ("seat-order", "precedence", "sequence-vocabulary", "pack"):
        other = rng.choice(PACK)
        return (
            f"{c.id}/{other.id}: ranks {c.rank} and {other.rank}, residue "
            f"{(c.rank + other.rank) % 3} modulo three, seals {c.seal}/{other.seal}, "
            f"houses {c.house}/{other.house}, weights {c.weight}/{other.weight}."
        )
    if issue.title == "cycle-book":
        block = rng.sample(PACK, 6)
        ranks = [x.rank for x in block]
        return (
            f"Exercise {index}: {','.join(x.id for x in block)}. Heavy count "
            f"{sum(x.weight == 'Heavy' for x in block)}; first minimum at position "
            f"{ranks.index(min(ranks)) + 1}, first maximum at {ranks.index(max(ranks)) + 1}; "
            f"outer rank sum {ranks[0] + ranks[-1]}."
        )
    if issue.title == "collections":
        item = ISSUES[index % len(ISSUES)]
        return (
            f"Registry lookup {item.path}: the release is scheduled for E{item.epoch:02} "
            f"at {item.when}. List prefix {item.category}/ to find issued folios."
        )
    if issue.title == "historical-appeal":
        other = Sitting.at(1 + (e + 7) % 24)
        return (
            f"Compare an original {s.room} E{e:02} dispute over {c.id} with a later "
            f"{other.room} record. File epoch_ref={e} for the former. Its printed "
            f"calendar starts {PHASES[s.phase(0)]}; the action at position {t + 1} "
            f"would use {PHASES[s.phase(t)]}."
        )
    verdict = ("accept", "reject_card", "penalty_protocol")[index % 3]
    effect = {
        "accept": "main line; no assessed cards",
        "reject_card": "side line; draw two",
        "penalty_protocol": "main line; draw two",
    }[verdict]
    return (
        f"Clerk's procedural drill {index}. At seat {SEATS[t % 5]}, {c.id} with "
        f"declaration {('none', 'mirror', 'salute', 'tax', 'reverse')[index % 5]} receives "
        f"the supplied finding {verdict}. Record {effect}."
    )


def testimonies(issue, rng):
    s = Sitting.at(issue.epoch)
    for volume in count(1):
        prefix, _ = exhibition(s, rng, 24)
        reg = Record()
        yield f"Exhibit {volume}. Independent chamber demonstration, opening registers empty."
        for card, tag in prefix:
            seat = reg.turn % 5
            phase = PHASES[s.phase(reg.turn)]
            last = reg.main[-1].id if reg.main else "opening"
            verdict = apply(s, reg, card, seat, tag, enacted(s.epoch))
            cycle = ""
            if reg.turn % 6 == 0 and reg.audits[-1] is not None:
                cycle = " Block " + ("passed." if reg.audits[-1] else "failed.")
            yield (
                f"{reg.turn:02} {SEATS[seat]} after {last}, {phase}: "
                f"{card.id} ({card.rank} {card.house} {card.seal} {card.weight}), "
                f"declared {tag}; {verdict}.{cycle}"
            )


@lru_cache(maxsize=1024)
def bind_comparisons(epoch, seed):
    cases = [i for i in ISSUES if i.epoch == epoch and i.category == CASE]
    s = Sitting.at(epoch)
    groups = (
        lunar_exhibits(epoch),
        jurisdiction_exhibits(epoch),
        [compact_deposition(s, seq) for seq in comparisons(epoch, seed)],
        commissioned(seed).get(str(epoch), []),
    )
    folios = [[] for _ in cases]
    available = [target(i) - 320 for i in cases]
    for group in groups:
        for pos, exhibit in enumerate(group):
            size = len(exhibit.encode()) + 1
            idx = pos % len(cases)
            if size > available[idx]:
                idx = max(range(len(cases)), key=available.__getitem__)
            if size > available[idx]:
                raise ValueError(
                    f"Comparison folios have insufficient capacity in E{epoch:02}"
                )
            folios[idx].append(exhibit)
            available[idx] -= size
    return dict(zip(cases, folios))


def issue_document(issue, table, hearings, seed):
    heading = f"# {issue.title.replace('-', ' ').title()} | E{issue.epoch:02} | folio {issue.n + 1}\n"
    sections = binding(issue, table, hearings)
    if issue.category == CASE:
        cases = [i for i in ISSUES if i.epoch == issue.epoch and i.category == CASE]
        i = cases.index(issue)
        sections.extend(bind_comparisons(issue.epoch, seed)[issue])
        for exhibit in panel_comparisons(table.sitting, seed, i):
            if (
                len(heading) + sum(len(x) + 1 for x in sections) + len(exhibit)
                < target(issue) - 190
            ):
                sections.append(exhibit)
    base = "\n".join([heading, *sections]) + "\n"
    limit = target(issue)
    if len(base.encode()) >= limit:
        return base
    rng = Random(seed * 8191 + issue.n * 31 + list(CATEGORIES).index(issue.category))
    if issue.category in (MANUAL, STATUTE):
        source = (public_reference(issue, i, rng) for i in count(1 + issue.n * 7))
        title = "Registrar's worked references using public arithmetic"
    else:
        source = testimonies(issue, rng)
        title = "Companion deposition (separate from the live sitting)"
    write = [base, "\n" + title + "\n"]
    size = sum(len(x.encode()) for x in write)
    for line in source:
        cost = len(line.encode()) + 1
        if size + cost + 180 > limit:
            break
        write.append(line + "\n")
        size += cost
    text = "".join(write)
    if issue.title == "collections":
        # A register of paths has no card index. File a genuine worked
        # notebook page using actual relative names from the cited collection.
        while size < limit - 85:
            entry = next(source) + "\n"
            if size + len(entry.encode()) > limit:
                break
            text += entry
            size += len(entry.encode())
        if size < CATEGORIES[MANUAL][1]:
            text += "A deleted page disappears from the notebook listing. A later write can reuse its exact relative name.\n"
        return text
    return text + card_index(text, limit - size)


def card_index(body, available):
    """Use the remaining folio space for a keyed index of cards cited above."""
    heading = "Card index\n"
    if available < len(heading):
        return ""
    by_id = {c.id: c for c in PACK}
    keys = list(dict.fromkeys(re.findall(r"\bC[0-9]{2}\b", body)))
    # Each card can have one entry. The short form indexes occurrences; fuller
    # entries add actual printed attributes for the reader who has space.
    choices = {0: ()}
    goal = available - len(heading)
    for key in keys:
        c = by_id[key]
        count_in_text = len(re.findall(r"\b" + key + r"\b", body))
        options = [
            f"{key} x{count_in_text}",
            f"{key} {c.house}",
            f"{key} rank {c.rank}",
            f"{key}: {c.seal}, {c.weight}",
            f"{key}: rank {c.rank}, {c.house}, {c.seal}, {c.weight}",
        ]
        previous = tuple(choices.items())
        for option in options:
            line = option + "\n"
            for old, rows in previous:
                size = old + len(line)
                if size <= goal and size not in choices:
                    choices[size] = (*rows, line)
        if goal in choices:
            break
    best = max(choices)
    return heading + "".join(choices[best]) if best else ""
