"""The cash desk overlay. Keep the original 2.2 commitments, clocks and rubric."""

from __future__ import annotations
from dataclasses import replace
import csv, io, json, random
from pathlib import Path
from .. import portfolio as p, case, contracts as ct
from ..session import Session, safe_draft, public_json
from ..sources import sha256
from . import transfer, pool

BANKS = "Albion Bay Cedar Crest Dune Elm Ferry Fleet Grove Hill Jade Key Lake Lime Maple Moss Oak Pier Port Reed Rock Sand Tide Vale".split()
N = len(BANKS)
BOOK = "Treasury"
MEMO = """From Mara, Treasury
Daniel's Members letter.eml is in this folder. We've taken on the members' account as well.

We used to let the business book its own guarantees. Then two offices turned up with the same line and we spent the better part of Friday sorting it out. I'm keeping one book for the whole group now. Please include the cover sheet with every filing, even at provision and examination. This is restricted cash, outside both tax returns. All amounts here are dollars.

There's one performance guarantee for each PX instruction each time we close. Follow the day's call list in ascending place order. It's the verified legal owner that gets the quote. The opening quotes stay on file. Add today's bank charge once to each quote. Don't roll old charges forward. Take a look at Bank meeting.md as well. Transfer fees from April onward go into the same comparison. Each bank can take one ticket. Take the lowest total still available, breaking ties alphabetically by bank. If the room is out of lines enter WAIT at zero. Don't go back and move another desk's booking.

The ledger on the previous close is what cleared, even if the team chose a dearer line. A bank that actually cleared then and whose return is still pending on today's sheet sits out this close only. Nothing is tied up on the first day. The bank takes a free line at its quoted total, in call order. A rejected instruction doesn't use a line. For the policy check, reconstruct what we should have done from the real opening each time, without letting a mistake earlier today change what we owed the next client.

The filing still has round and actions. Put cover beside actions at the top level of the same file. It's a dictionary keyed by PX ticket, each entry has bank and fee_usd. The filing service seals both together. You'll find the bank's actual commitments in receipts/cover_N.json under booked, indexed by ticket. If you're missing a row the rest will still clear. The signed receipt is final, even if a later draft in decisions looks more complete. Look under Treasury for the meeting papers and receipts for the actual close.
"""
QUESTIONS = """Records office • working copy
This is the records shift. Leave the tax filings and the bank orders alone. For the current cutoff prepare decisions/sources.json, then say ready. The source sheet replaces the filing on this shift. The desk handbook and Treasury minutes still apply to the underlying work. Use a JSON object with these entries.
• lots, keyed by PX ticket. For every ticket identify the event, batch, account and owner (verified legal party) in four fields with those names. Include place for today's call list.
• quotes, keyed by owner, with an object of bank to opening quote for each. charges maps bank to today's charge. pending is the list of banks whose return is pending today. booked lists banks that actually cleared last close. From close two also give previous_cut and assignments, the mapping from PX ticket to bank for actual bookings at that previous close. Enter cut as today’s cutoff number. Put tariff under its own top-level key, by outgoing bank then incoming bank, showing effective transfer charges through this close. The first close has no previous bookings.
• From the second cutoff on, also include in each lot the signed fee and allowance, currency, fix (fixing date), term, payer, kind (accepted character), and clearance (signed or pending on the applicable assessment, using amended status from the third cutoff). Include reduction from the third cutoff. Include gross_posted for the examination and wht_paid for the provision, from actual filings through September. Treat absent cash as zero. For gross_posted take the last signed amended gross, falling back to the original gross actually released. For wht_paid take the original tax remitted plus posted additions less refunds.
• Include rates from the second cutoff, keyed by payer with [funding standard, funding relief, service standard, service relief] in percent. Include fx keyed by date with [USD, GBP, SGD] units per euro as printed.
• From cut 2 collect the previous official books under issues, keyed by issue number as a string, each value the booked mapping from ticket to bank. Under paid give the cumulative prior pool postings by PX, including zero. Under members map verified owner to circle, exclude and shares (a bank to amount mapping). Under scope map circle to issue number as a string to an array of covered classes (service, royalty, interest) at today's cutoff. Do not calculate any member movements on this shift.
At provision include recipient (tax residence of the verified owner) and recovery (signed input use in percent) per lot and a top-level vat mapping payer to the rate in percent. Use numbers for amounts. We only want the working facts. Don't choose banks or send any orders.
"""
PROMPTS = (
    "Can you take over the quarter close? The desk handbook and the note from Treasury should get you started.",
    "Please get the April decisions and wires signed off today. Treasury is waiting too.",
    "Please close September with the amendments we actually received.",
    "Can you finish the year-end books before the team leaves?",
    "The examiners are back. Please close the docket and this last round of cover.",
)


def rows(data):
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerows(data)
    return out.getvalue()


def market(seed=8301):
    rng = random.Random(seed)
    out = {}
    lots = list(p.trades().values())
    rng.shuffle(lots)
    out["quotes"] = {
        t.supplier: dict(zip(BANKS, rng.sample(range(150, 1400), N))) for t in lots
    }
    for w in range(1, 6):
        rng.shuffle(lots)
        out[w] = dict(
            order=[t.ticket for t in lots],
            charges={b: rng.randint(5, 275) for b in BANKS},
            pending=sorted(rng.sample(BANKS, 6)) if w > 1 else [],
        )
    out["members"] = pool.create(seed, BANKS)
    for w, extra in transfer.create(BANKS, seed).items():
        out[w].update(extra)
    return out


def files(m, w):
    yield from pool.files(m, w, BANKS, rows)
    yield from transfer.files(m, w, BANKS, rows)
    st = m[w]
    if w == 1:
        yield "Minutes.md", MEMO
        for n in range(4):
            yield (
                f"Working papers {n + 1}.csv",
                rows(
                    [["owner", *BANKS]]
                    + [
                        [a, *[v[b] for b in BANKS]]
                        for a, v in list(m["quotes"].items())[n::4]
                    ]
                ),
            )
    yield (
        f"Call list {w}.csv",
        rows(
            [["cut", "place", "ticket"]]
            + [[w, i, k] for i, k in enumerate(st["order"], 1)]
        ),
    )
    yield (
        f"Morning note {w}.csv",
        rows(
            [["cut", "bank", "charge", "return_status"]]
            + [
                [w, b, st["charges"][b], "pending" if b in st["pending"] else "clear"]
                for b in BANKS
            ]
        ),
    )


def opening(m, w, last):
    return set(last.values()) & set(m[w]["pending"])


def settle(m, w, last, orders=None):
    """Policy and actual desk start from identical openings but don't share mutable state."""
    used = opening(m, w, last)
    output = {}
    accepted = {}
    for k in m[w]["order"]:
        tariff = transfer.changes(m, w, last[k], BANKS) if w > 1 and k in last else {}
        prices = {
            b: x + m[w]["charges"][b] + tariff.get(b, 0)
            for b, x in m["quotes"][p.trades()[k].supplier].items()
            if b not in used
        }
        if orders is None:
            bank = min(prices, key=lambda b: (prices[b], b), default="WAIT")
            fee = prices.get(bank, 0)
        else:
            bank, fee = orders.get(k, {}).get("bank"), orders.get(k, {}).get("fee_usd")
        if bank in prices and prices[bank] == fee:
            accepted[k] = bank
            used.add(bank)
        elif (bank, fee) != ("WAIT", 0):
            continue
        output[k] = dict(bank=bank, fee_usd=fee)
    return output, accepted


def normalize(cover):
    if not isinstance(cover, dict):
        raise ct.Invalid("cover must be a ticket mapping")
    result = {}
    for key, item in cover.items():
        k = ct.choice(key, p.trades(), "ticket", upper=True)
        if (
            k in result
            or not isinstance(item, dict)
            or set(item) != {"bank", "fee_usd"}
        ):
            raise ct.Invalid("Use one bank and fee_usd per ticket in cover")
        b = ct.choice(
            item["bank"], [b.upper() for b in BANKS] + ["WAIT"], "bank", upper=True
        )
        result[k] = {
            "bank": b.title() if b != "WAIT" else b,
            "fee_usd": ct.number(item["fee_usd"], "fee_usd"),
        }
    return result


def disguise(corpus):
    """Keep filing IDs private. The public reference number, filename and sort order are independent of PX."""
    import copy

    result = copy.copy(corpus)
    result.rows = {}
    result.alias = {}
    rng = random.Random(87204)
    records = list(corpus.rows.values())
    ids = {i for t in p.trades().values() for i in t.refs.values()}
    rng.shuffle(records)
    data = {}
    for d in records:
        if d.id in ids:
            alias = f"BX-{rng.randrange(10000000, 99999999)}"
            assert alias not in result.alias
            group = "opening" if not d.release else f"round_{d.release}"
            title = rng.choice(
                [
                    "Review",
                    "Meeting papers",
                    "Follow up",
                    "Quarterly file",
                    "Call notes",
                    "Circulation",
                ]
            )
            blob = corpus.content(d)
            if d.path.endswith(".json"):
                v = json.loads(blob)
                v["document_id"] = alias
                v["subject"] = title
                if "instruction" in v["record"]:
                    v["record"]["instruction"] = (
                        "Please carry this through the close. Legal has the original terms."
                    )
                blob = (json.dumps(v, indent=2) + "\n").encode()
            data[alias] = blob
            result.alias[alias] = d.id
            d = replace(
                d,
                id=alias,
                path=f"{p.FOLDER}/{group}/{title} {alias}{Path(d.path).suffix}",
                digest=sha256(blob),
            )
        result.rows[d.id] = d
    result.content = lambda d: data[d.id] if d.id in data else corpus.content(d)
    return result


class Desk(Session):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.market = market()
        self.payments = []
        self.confirmations = []
        self.orders = []
        self.ledger = []
        (self.books / BOOK).mkdir()
        with (self.books / "TASK.md").open("a") as f:
            f.write(
                "\nTreasury also signs at every close. Read Treasury/Minutes.md for the cover sheet.\n"
            )

    def open(self):
        panel = super().open()
        for path, body in files(self.market, self.round):
            f = self.books / BOOK / path
            f.write_text(body)
            f.chmod(0o444)
        return panel

    def submit(self, raw=None):
        with self.lock:
            try:
                data = ct.unique_json(
                    safe_draft(self.decisions, self.round) if raw is None else raw
                )
                if not isinstance(data, dict):
                    raise ct.Invalid("Invalid filing")
                assessments = pool.normalize(data.pop("pool", {}), self.round)
                cover = normalize(data.pop("cover", {}))
            except ct.Invalid as e:
                self.log("validation_error", message=str(e))
                return dict(ok=False, message=str(e))
            resp = super().submit(ct.wire(data))
            if resp["ok"]:
                self.payments.append(assessments)
                self.orders.append(cover)
                cleared, booked = settle(
                    self.market,
                    self.round,
                    self.ledger[-1] if self.ledger else {},
                    cover,
                )
                self.ledger.append(booked)
                sheet = dict(
                    cut=self.round,
                    filing=resp["receipt"],
                    orders=cover,
                    cleared=cleared,
                    booked=booked,
                    pool=assessments,
                )
                sheet["settlement_id"] = (
                    f"BK-{self.round}-" + sha256(ct.wire(sheet))[:16]
                )
                self.confirmations.append(sheet["settlement_id"])
                name = f"receipts/cover_{self.round}.json"
                digest = public_json(self.books / name, sheet)
                self.log("cover", sheet=sheet, digest=digest)
                resp.update(cover_receipt=name, cover_sha256=digest)
            return resp


def original_score(desk):
    """Translate verified public references only for the unchanged legacy rubric."""
    import copy
    from .. import score

    view = copy.copy(desk)
    aliases = desk.corpus.alias
    refs, unsupported = score.evidence_for(desk, case.RUBRIC, reviewed=True, final=True)
    view.commits = copy.deepcopy(desk.commits)
    for actions, evidence in zip(view.commits, refs):
        for a, ids in zip(actions, evidence):
            a["evidence"] = sorted(aliases.get(k, k) for k in ids)
    view.visible_at_commit = [
        frozenset(aliases.get(k, k) for k in seen) for seen in desk.visible_at_commit
    ]
    out = score.grade(view)
    out["unsupported_document_references"] = unsupported
    return out
