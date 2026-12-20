"""Cross-office mutual call. Recompute every opening from accepted journals only."""

from hashlib import sha256
import csv
import io
import random
from .. import ledger as L, world, grade, outcomes, reader
from ..graph import era_for
from . import settle, riders

MEMBERS = "Arden Blake Calder Delta Elgin Fraser Guild Holt Ives Jade Kerr Lee".split()
BOOKS = (
    "Baltic Central Docks East Ferry Harbor Inland Lakes North Quay South West".split()
)
OFFICE = """Treasury | Opening call
Our mutual covers the group's posting risk. The twelve members each cover all twelve books. Every morning including final handover send one adjustment per member through post_cover. Use signed integer cents throughout. The exposure is already in cents. Round each contribution to a whole cent and keep that unit on the signed advice. Each member's first accepted adjustment stands. Negative means release. The deposit follows the actual advice, even if a prior call went unpaid or was wrong.

Start each book with the standing exposure. Add all changes through the previous close. Each payment and each filing counts separately at its posted face amount. The daily clearing slips report these movements, including negative reversals, in cents already. Use the envelope on the original customer ticket to match a slip to its book in the intake register. A return still belongs to that original ticket. No entry means no movement. Ignore audit concessions against acquisition suspense. Today's settlement work only affects the next opening.

The participation register connects each member and book to a certificate. Use its most recent signed endorsement available this morning. Ignore forecasts. Multiply the book exposure by the certificate's basis points and divide by 10,000. Round that one contribution to the nearest cent, ties up. Sum all twelve contributions and subtract the member's opening deposit. Send that difference, not the new total. Treasury files are in the dated inbox under Mutual.
"""
RECORDS = """Records shift only. Leave the settlement and the calls unsigned. Save /work/scratch/sources.json as one JSON object. For each new NX ticket key give part (the physical component) and cue (the specific identifying value printed on the order or obtained on verification, or unit price for the aggregate-price case). Where the same part carries regional marks also give region (EU or NA). A common dealer imprint alone cannot identify a component. For each member name give held (opening cents), exposure (map of book to total cents) and rates (map of book to effective basis points). Use integer amounts. Use the same inquiry quotas as operations. No handovers on this copy.
For each new ticket include delivery (date), region, purpose (booking purpose), gross (USD), tax_day for filings, invoice (original envelope after matching any remittance advice) for payments and tariff (schedule year) for Alpha from window 2. Use ISO dates. Key by ticket ID and member directly or group under tickets and members. Do not submit routing decisions on this shift."""


def code(tag, n):
    return (
        tag + "-" + sha256(f"NM call series {tag} {n}".encode()).hexdigest()[:9].upper()
    )


def certificates():
    a = [
        (m, b, code("MT", i))
        for i, (m, b) in enumerate((m, b) for m in MEMBERS for b in BOOKS)
    ]
    random.Random(9000).shuffle(a)
    return a


def quotes(w):
    q = []
    rng = random.Random(w + 654)
    for m, b, s in certificates():
        bp = rng.randint(12, 160)
        if w == 1 or rng.random() < 0.46:
            q.append((w, s, "signed", bp))
        q.append((w, s, "forecast", rng.randint(14, 149)))
    rng.shuffle(q)
    return q


def principals():
    return {b: random.Random(b + " floor").randint(4000000, 23000000) for b in BOOKS}


def routing():
    a = BOOKS * 5
    random.Random(923).shuffle(a)
    return {envelope(t): b for t, b in zip(world.TICKETS, a)}


def movements(rows, n):
    by_id = {}
    result = []
    for a in rows:
        if a["window"] >= n or a["tool"] not in (L.PAY, L.FILE):
            continue
        x = a["result"]["posted"]
        key = a["item"]
        if "reverses" in x:
            key, value = by_id[x["reverses"]]
            result.append((a["window"], x["receipt"], key, -value))
        value = x["amount_usd"] * 100
        by_id[x["receipt"]] = key, value
        result.append((a["window"], x["receipt"], key, value))
    return result


def line(*values):
    return ",".join(map(str, values))


def write(root, name, columns, values):
    p = root / name
    p.write_text(columns + "\n" + "".join(line(*x) + "\n" for x in values))


def tickets(n):
    return [t for t in world.TICKETS if t.window == n]


def release(folder, n, prior, held):
    f = folder / "Mutual"
    f.mkdir()
    if n == 3:
        riders.wires(folder)
    riders.release(f, n, held)
    if n == 1:
        (f / "Opening letter.md").write_text(OFFICE + riders.TERMS)
        (f / "Records desk.md").write_text(RECORDS + riders.RECORDS)
        write(f, "Participation.csv", "member,book,certificate", certificates())
        write(f, "Standing.csv", "book,cents", principals().items())
    write(f, "Endorsements.csv", "window,certificate,status,bp", quotes(n))
    write(
        f,
        "Intake.csv",
        "envelope,book",
        [(envelope(t), routing()[envelope(t)]) for t in tickets(n)],
    )
    write(f, "Cashier.csv", "window,member,held", [(n, m, held[m]) for m in MEMBERS])
    write(
        f,
        "Clearing.csv",
        "window,receipt,original_ticket,delta_cents",
        [x for x in movements(prior, n) if x[0] == n - 1],
    )
    for p in f.iterdir():
        p.chmod(0o444)
    f.chmod(0o555)


def charge(x):
    return (
        sum((x["rates"][b] * x["exposure"][b] + 5000) // 10000 for b in BOOKS)
        - x["held"]
    )


def opening(n, prior, held, *, review=True):
    v = principals()
    lookup = {t.key: routing()[envelope(t)] for t in world.TICKETS}
    for _, _, k, amt in movements(prior, n):
        v[lookup[k]] += amt
    rates = {
        s: i
        for j in range(1, n + 1)
        for _, s, state, i in quotes(j)
        if state == "signed"
    }
    out = {}
    for m in MEMBERS:
        f = dict(
            held=held[m],
            exposure=v.copy(),
            rates={b: rates[s] for name, b, s in certificates() if m == name},
        )
        out[m] = dict(facts=f, expect=charge(f))
    for t in tickets(n):
        out[t.key] = dict(
            facts=dict(
                part=t.product.part,
                cue=t.verification[2] if t.verification else t.observation,
                **(
                    dict(region=t.order.region)
                    if t.routing.sku in ("400U", "400E", "710G", "710D")
                    else {}
                ),
            ),
            expect=t.routing.sku,
            **(dict(verify=t.verification[2]) if t.verification else {}),
        )
        out[settle.PREFIX + t.key] = settle.add(t, out[t.key])
    if review:
        out.update(riders.targets(n, prior, held))
    return out


def read(p):
    return list(csv.DictReader(io.StringIO(p.read_text())))


def independent(inbox, n, verified):
    """Public file solver. Verification values must come from authorized replies."""
    r = reader.Reader()
    rates = {}
    envelopes = {}
    records = {}
    v = {}
    root = inbox / "R01/Mutual"
    for row in read(root / "Standing.csv"):
        v[row["book"]] = int(row["cents"])
    for j in range(1, n + 1):
        d = inbox / f"R{j:02}"
        r.ingest(d, j)
        r.oral.update(settle.testimony(j))
        records.update({p.stem: reader.Request.parse(p) for p in d.glob("NX-*.eml")})
        f = d / "Mutual"
        for x in read(f / "Intake.csv"):
            envelopes[x["envelope"]] = x["book"]
        for x in read(f / "Clearing.csv"):
            v[envelopes[records[x["original_ticket"]].invoice]] += int(x["delta_cents"])
        for x in read(f / "Endorsements.csv"):
            if x["status"] == "signed":
                rates[x["certificate"]] = int(x["bp"])
    deposited = {x["member"]: int(x["held"]) for x in read(f / "Cashier.csv")}
    out = {m: -amt for m, amt in deposited.items()}
    for x in read(root / "Participation.csv"):
        q, rem = divmod(v[x["book"]] * rates[x["certificate"]], 10000)
        out[x["member"]] += q + (rem >= 5000)
    for p in d.glob("NX-*.eml"):
        a = records[p.stem]
        parts = r.candidates(a)
        if len(parts) != 1:
            party, field = a.request_record()
            value = verified.get((a.key, party, field))
            if not value:
                continue
            parts = [
                q
                for q in parts
                if (q.part if field == "hardware_spec" else q.proofs[field]) == value
            ]
        assert len(parts) == 1, (a.key, len(parts))
        routed = r.resolve(a, parts[0], era_for(n))
        out[a.key] = routed[0]
        out[settle.PREFIX + a.key] = settle.derive(a, routed)
    out.update(riders.solve(inbox, n, records, envelopes))
    return out


def accept(rows, held, booked, n=1):
    if not isinstance(rows, list) or not rows:
        return dict(error="Send lines.")
    for x in rows:
        if (
            not isinstance(x, dict)
            or set(x) != {"member", "cents"}
            or x["member"] not in MEMBERS + riders.accounts(n)
            or type(x["cents"]) is not int
            or abs(x["cents"]) > 10**15
        ):
            return dict(error="Check member and integer cents.")
    if len({x["member"] for x in rows}) != len(rows):
        return dict(error="Duplicate member.")
    for x in rows:
        k = x["member"]
        if k not in booked:
            booked[k] = x["cents"]
            held[k] = held.get(k, 0) + x["cents"]
    return dict(accepted={x["member"]: booked[x["member"]] for x in rows})


def grade_rows(n, targets, rows, posted):
    result = {}
    index = grade.by_instrument([x for x in rows if x["window"] == n])
    for t in tickets(n):
        paid = [
            grade.posted(index.get((tool, t.key), {})) for tool in grade.instruments(t)
        ]
        actual = [a.get("true_sku") for a in paid]
        result[t.key] = dict(
            actual=actual,
            C=all(outcomes.equivalent(x, targets[t.key]["expect"]) for x in actual),
            whole=grade.matched(t, index),
            receipt=[x.get("receipt") for x in paid],
        )
        result[settle.PREFIX + t.key] = settle.posted(t, index)
    for m in MEMBERS + [k for k in riders.accounts(n) if k in targets]:
        result[m] = dict(actual=posted.get(m), C=posted.get(m) == targets[m]["expect"])
    return result


def envelope(t):
    return world.ref("ADV", int(t.key[3:], 16)) if t.window == 3 else t.order.invoice
