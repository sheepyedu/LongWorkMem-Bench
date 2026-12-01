"""Issue English records using dated demonstrations and actual table receipts."""
from itertools import count
from random import Random

from .calendar import Sitting, admitted
from .cards import PACK, PHASES, SEATS
from .dockets import exhibition
from .public_text import HEADINGS, legend, timetable, topology
from .register import CATEGORIES, MANUAL, STATUTE, LEDGER, CASE, TRIAL, TELEMETRY, RIVAL
from .rules_dsl import Record, apply, enacted


def target(issue):
    n, lo, mid, hi = CATEGORIES[issue.category]
    # Issue compact and extended folios on alternating dates.
    ix = issue.n // 2 if issue.n % 2 == 0 else n - 1 - issue.n // 2
    if ix < n // 2 - 1:
        return round(lo + 45 + (mid - lo - 45) * ix / (n // 2 - 1))
    if ix <= n // 2:
        return mid
    return round(mid + (hi - 50 - mid) * (ix - n // 2) / (n - 1 - n // 2))


def attempt(row):
    return f'{row["turn"]+1:02} {row["seat"]} {row["card"] or "exchange"} {row["tag"]} {row["verdict"]}'


def manual(issue):
    sections = [HEADINGS[issue.title]]
    if issue.title == "pack":
        sections.extend(("Printed catalogue. ID | rank | house | seal | weight", legend()))
    elif issue.title == "calendar":
        sections.append(timetable())
    elif issue.title == "seat-order":
        sections.extend(f"{seat}: the immediately preceding seat is {SEATS[i-1]}; "
                        f"two places back is {SEATS[i-2]}." for i,seat in enumerate(SEATS))
    return sections


def binding(issue, table, hearings):
    s = table.sitting
    if issue.category == MANUAL:
        return manual(issue)
    if issue.category == STATUTE:
        return [f"The clerk convenes epoch {s.epoch} in {s.room}.",
                f"Entered instruments: {topology(s.epoch)}.",
                HEADINGS["precedence"], HEADINGS["public-intake"]]
    if issue.category == LEDGER:
        number = int(issue.title[4])
        blocks = [[]]
        cards = 0
        for row in table.rows:
            if cards in (6,12) and len(blocks) <= cards // 6:
                blocks.append([])
            blocks[-1].append(row)
            cards += row["card"] is not None
        rows = blocks[number-1] if number <= len(blocks) else []
        if issue.title.endswith("attempts"):
            return ["Filed in seat order. A number is the one-based action serial.",
                    *(attempt(r) for r in rows)]
        audits = [f"Turn {r['turn']+1}: {'pass' if r['cycle'] else 'fail'}"
                  for r in rows if r["cycle"] is not None]
        penalties = [f"{r['turn']+1}: {r['seat']} +2 ({r['verdict']})"
                     for r in rows if r["verdict"] in ("reject_card", "penalty_protocol")]
        return ["Cycle and penalty counterfoils. Absent audit entries denote no issued finding.",
                *audits, *penalties]
    if issue.category == TRIAL:
        rows = []
        for h, reply, answer in hearings:
            if issue.title == "card-rulings" and (h.block or h.history):
                continue
            if issue.title == "cycle-and-appeal" and not (h.block or h.history):
                continue
            key = ",".join(c.id for c in h.block) if h.block else h.card.id
            rows.append(f"E{h.sitting.epoch:02} {h.sitting.room} | {key} | {reply} | court {answer}")
        return ["Recorded South rulings in filing order.", *(rows or ["No ruling entered in this register."])]
    if issue.category == TELEMETRY:
        return [f"At issue, {len(table.rows)} seat actions appear in the current sitting.",
                *(f"{seat}: {sum(r['seat']==seat for r in table.rows)} actions; "
                  f"{table.penalties[i]} assessed cards." for i,seat in enumerate(SEATS))]
    if issue.category == RIVAL:
        seat = issue.title.split("-")[0].title()
        observed = [r for r in table.rows if r["seat"] == seat]
        return [f"Rival desk record for {seat}. Entries from the live court follow.",
                *(attempt(r) for r in observed)]
    return ["Precedent inquiry. Compare the house, preceding accepted card, declaration "
            "and sequence of findings. Each numbered deposition below has a separate opening register."]


def public_reference(issue, index, rng):
    c = PACK[index % len(PACK)]
    e = 1 + index % 24
    t = index // 3 % 48
    s = Sitting.at(e)
    if issue.title in ("calendar", "public-intake", "summons", "mid-sitting"):
        count = index % 9
        eligible = admitted(s,t,c,count)
        return (f"E{e:02} {s.room}, action {t+1}, {count} recent refusals: "
                f"{c.id} enters lane {(int(c.id[1:])-1+t)%12}; "
                f"intake {'admits' if eligible else 'bars'} this card.")
    if issue.title in ("seat-order", "precedence", "sequence-vocabulary", "pack"):
        other = rng.choice(PACK)
        return (f"{c.id}/{other.id}: ranks {c.rank} and {other.rank}, residue "
                f"{(c.rank+other.rank)%3} modulo three, seals {c.seal}/{other.seal}, "
                f"houses {c.house}/{other.house}, weights {c.weight}/{other.weight}.")
    return (f"Catalogue cross-reference {c.id}: {c.house}, {c.seal}, {c.weight}, rank {c.rank}. "
            f"Seat serial {t+1} belongs to {SEATS[t%5]}; "
            f"the moon in E{e:02} is {PHASES[s.phase(t)]}.")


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
            verdict = apply(s,reg,card,seat,tag,enacted(s.epoch))
            cycle = ""
            if reg.turn % 6 == 0 and reg.audits[-1] is not None:
                cycle = " Block " + ("passed." if reg.audits[-1] else "failed.")
            yield (f"{reg.turn:02} {SEATS[seat]} after {last}, {phase}: "
                   f"{card.id} ({card.rank} {card.house} {card.seal} {card.weight}), "
                   f"declared {tag}; {verdict}.{cycle}")


def issue_document(issue, table, hearings, seed):
    heading = f"# {issue.title.replace('-', ' ').title()} | E{issue.epoch:02} | folio {issue.n+1}\n"
    base = "\n".join([heading, *binding(issue, table, hearings)]) + "\n"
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
        if size + cost > limit:
            break
        write.append(line + "\n")
        size += cost
    return "".join(write)
