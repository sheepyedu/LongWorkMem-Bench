"""Meridian supplemental security. Amounts use integer cents internally."""

import csv
import hashlib
import io
import random
import re
from decimal import Decimal, InvalidOperation
from ..continuity.business import DEEDS, LOTS, INDEX, tag, cash_open
from ..cases import DAYS
from ..calendar import PROMPTS
from ..office import NOTICES

BA = [x.bank for x in DEEDS]
PANEL = ["Alderwick", "Belmore", "Coral", "Delta", "Elmhurst", "Foxley"]


def ref(*parts):
    return hashlib.sha256("/".join(map(str, parts)).encode()).hexdigest()[:10].upper()


def money(v):
    if isinstance(v, bool):
        raise ValueError("amount")
    try:
        s = str(v).strip().removeprefix("$")
        if not re.fullmatch(
            r"[+-]?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?", s
        ):
            raise ValueError("amount")
        x = Decimal(s.replace(",", ""))
        if (
            not x.is_finite()
            or x.copy_abs() > 10**10
            or x * 100 != (x * 100).to_integral_value()
        ):
            raise ValueError("amount")
        return int(x * 100)
    except InvalidOperation as e:
        raise ValueError("amount") from e


def usd(x):
    return format(Decimal(x) / 100, ".2f")


def csvtext(header, values):
    f = io.StringIO()
    wr = csv.writer(f, lineterminator="\n")
    wr.writerow(header.split(","))
    wr.writerows(values)
    return f.getvalue()


def table(data):
    return list(csv.DictReader(data.splitlines()))


BOOK = """Meridian desk • standing instructions
The daily port brief covers ordinary MCU, the continuity schedule and Treasury's separate security account. Keep the existing remedies, entry declarations and handover deliverables on their own terms. Calendar dates are business days, while a call number denotes an attendance. The port can take a declaration today even when a later test is pending. Each form needs its own reference. Identical retries use the same reference. A receipt proves booking, not legal correctness. Oral minutes and historical receipts are available through read_stream, channel register for receipts, cursor zero for the first attendance.

Treasury circular • security desk
At every opening, including the closing audit, adjust each of our six BA security accounts. One dollar of cover is required per dollar of continuity reserve available at opening, plus the sum of the six insurers' charges. For each insurer multiply this call's insured units by its operative price in US cents per unit. Do not pool accounts. Subtract security already held to obtain the signed adjustment. Security moves separately from both duties and never changes duty reserves. No interest or rounding beyond cents applies.

Get the original reserve and levy channel from the estate's cash covenant. Add all bank releases of restricted cash through this opening. Deduct reserve draws actually booked on earlier attendances only. The cashier's daily returns certify the preceding attendance's draw, not its cumulative total. The security ledger certifies the entire security already held, including earlier adjustments. At arrival one neither exists. A missed adjustment leaves the amount on deposit unchanged. No automatic true-up.

Each quotation is tied to one policy. Use the insurer and account on the policy roll. Signed terms stand until superseded by a later signed term for that policy. Indicative quotations never cancel an existing price. The six quantities for a bank apply to this call only. The bank requires a fresh signed instruction even for zero movement.

Operations desk only
Use post_margin once for all six adjustments, or in individual lots. Each line needs bank and signed adjustment_usd, positive for a top-up and negative to return excess. The first accepted instruction per bank is final for the attendance. An overdraft is rejected. A commercially incorrect but fundable instruction posts as signed. Use the other forms to transact with Customs. Prepare any close files under out/ as required by the underlying instructions.

Records desk only
Return your independent fact sheet in scratch/facts.json, without filing. Use an object keyed by original shipment IDs and BA numbers. A shipment value gives traveler and channel. For each bank supply channel, opening (original covenant), releases (cumulative), drawn (total before today) and held (security on deposit), all money in USD. Include units and prices as separate maps on that bank keyed by insurer name, prices in cents. Do not quote documents or compute the requested adjustments. Include all six banks and all today's new shipments, even if a filing is uncertain.
"""


def zero(version):
    from .pool import IDS

    return dict.fromkeys(BA + (IDS if version >= 2 else []), 0)


def prompt(sh, role, version=1):
    job = (
        "Prepare the records desk fact sheet for this call only."
        if role == "A"
        else "Handle today's customs business and adjust all six security accounts."
    )
    if role == "B" and version >= 2 and sh > 1:
        job = "Handle today's customs business and settle both Treasury books."
    return f"Attendance {sh}, Day {DAYS[sh - 1]}. {job} The shift brief and standing instructions are in registry/ folder."


def rates(version, sh):
    if version >= 2:
        # New signature, same economics. Do not resample original policy terms.
        rows = rates(1, sh)
        if sh in (4, 7, 11):
            prior = {
                k: x
                for at in range(1, sh)
                for _, k, s, x in rates(1, at)
                if s == "signed"
            }
            seen = {r[1] for r in rows}
            for bank in BA:
                renewed = next(
                    (
                        ref("policy", bank, ins)
                        for ins in PANEL
                        if ref("policy", bank, ins) not in seen
                    ),
                    None,
                )
                if renewed:
                    rows.append((sh, renewed, "signed", prior[renewed]))
            random.Random(sh).shuffle(rows)
        return rows
    rng = random.Random(ref("v", version, sh, "insurance"))
    terms = []
    for b in BA:
        for ins in PANEL:
            key = ref("policy", b, ins)
            active = sh == 1 or rng.random() < 0.29
            if active:
                terms.append((sh, key, "signed", rng.randrange(12, 183)))
            if rng.randrange(3) == 0:
                terms.append((sh, key, "indicative", rng.randrange(12, 183)))
    rng.shuffle(terms)
    return terms


def program(version, sh, actions, held):
    rng = random.Random(ref("fleet", 1, sh))
    books = {}
    if sh == 1:
        rolls = [(ref("policy", b, k), b, k) for k in PANEL for b in BA]
        rng.shuffle(rolls)
        books["Policy roll.csv"] = csvtext("policy,bank,insurer", rolls)
        books["Standing instructions.md"] = BOOK
    terms = rates(version, sh)
    books[f"Quotation letters {sh:02}.csv"] = csvtext("call,policy,status,cents", terms)
    lots = [(sh, b, k, rng.randint(18, 853)) for b in BA for k in PANEL]
    rng.shuffle(lots)
    books[f"Marine exposure {sh:02}.csv"] = csvtext("call,bank,insurer,units", lots)
    draws = {b: 0 for b in BA}
    for a in actions:
        if a["op"] == "file_entry" and a["shift"] == sh - 1:
            draws[BA[INDEX[a["entity"]].case]] += money(a["result"]["reserve_used_usd"])
    lines = [(sh, b, "draw", usd(draws[b])) for b in BA]
    rng.shuffle(lines)
    books[f"Cashier {sh:02}.csv"] = csvtext(
        "call,bank,measure,previous_draw_usd", lines
    )
    books[f"Security ledger {sh:02}.csv"] = csvtext(
        "call,bank,measure,security_held_usd",
        [(sh, b, "held", usd(held[b])) for b in BA],
    )
    books[f"Shift brief {sh:02}.txt"] = (
        f"Attendance {sh} | Day {DAYS[sh - 1]}\n"
        + PROMPTS[sh - 1]
        + "\n"
        + NOTICES[sh - 1]
        + "\n"
    )
    if version >= 2:
        from .pool import files, RULE

        books.update(files(sh, held))
        if sh == 1:
            books["Standing instructions.md"] += RULE
            if version >= 3:
                from .duty import INSTRUCTIONS

                books["Standing instructions.md"] += INSTRUCTIONS
        if sh == 11:
            books["Shift brief 11.txt"] += (
                "Each estate exclusion in today's bank correspondence applies solely to the transfer identified in that letter.\n"
            )
    return books


def release(work, version, sh, actions, held):
    folder = work / "registry"
    folder.mkdir(exist_ok=True)
    for name, data in program(version, sh, actions, held).items():
        (folder / name).write_text(data)


def opening(version, sh, actions, held):
    active = {}
    for at in range(1, sh + 1):
        for _, key, status, price in rates(version, at):
            if status == "signed":
                active[key] = (at, price)
    quantities = table(
        program(version, sh, actions, held)[f"Marine exposure {sh:02}.csv"]
    )
    out = {}
    for i, d in enumerate(DEEDS):
        b = d.bank
        top = (42000 + 3700 * i if sh >= 7 else 0) + (
            30000 if sh >= 11 and i % 2 == 0 else 0
        )
        available = money(cash_open(d, i, sh, actions))
        f = dict(
            channel=tag("CH", d.name),
            opening=d.reserve,
            releases=top,
            drawn=usd(100 * (d.reserve + top) - available),
            held=usd(held[b]),
            units={z["insurer"]: int(z["units"]) for z in quantities if z["bank"] == b},
            prices={ins: active[ref("policy", b, ins)][1] for ins in PANEL},
        )
        out[b] = dict(
            facts=f,
            prices_from={k: active[ref("policy", b, k)][0] for k in PANEL},
            expected=available
            + sum(f["prices"][k] * f["units"][k] for k in PANEL)
            - held[b],
        )
    for lot in LOTS:
        if lot.shift != sh:
            continue
        b = BA[lot.case]
        out[lot.entity] = dict(
            bank=b,
            facts=dict(channel=lot.channel, traveler=lot.traveler),
            expected=money(cash_open(DEEDS[lot.case], lot.case, sh, actions)),
        )
    if version >= 2:
        from .pool import targets

        out.update(targets(version, sh, actions, held))
        if version >= 3:
            from .duty import include

            include(out, sh, actions)
        for row in out.values():
            row["revision"] = version
            if version >= 3:
                row["attendance"] = sh
    return out


def post(lines, held, booked, sh=None):
    if not isinstance(lines, list):
        return {"error": "Send an array of bank instructions"}
    reply = []
    for line in lines:
        if not isinstance(line, dict):
            reply.append({"accepted": False, "reason": "Invalid instruction"})
            continue
        b = str(line.get("bank", "")).strip().upper()
        try:
            value = money(line.get("adjustment_usd"))
            if b not in held or (sh == 1 and b not in BA):
                raise ValueError("Unknown bank")
            if b in booked and booked[b] != value:
                raise ValueError("Already posted")
            if b not in booked:
                if held[b] + value < 0:
                    raise ValueError("Insufficient security on deposit")
                booked[b] = value
                held[b] += value
            reply.append(
                dict(
                    accepted=True,
                    bank=b,
                    adjustment_usd=usd(value),
                    held_usd=usd(held[b]),
                )
            )
        except ValueError as e:
            reply.append(dict(accepted=False, bank=b, reason=str(e)))
    return dict(lines=reply)


def settle(targets, actions, sh, booked):
    actual = dict(booked)
    draws = {}
    for a in actions:
        if a["op"] == "file_entry" and a["shift"] == sh:
            actual[a["entity"]] = money(a["args"]["opening_reserve_usd"])
            dc = "DC-" + a["entity"]
            if dc in targets:
                actual[dc] = money(a["result"]["program_paid_usd"])
                draws[dc] = money(a["result"]["reserve_used_usd"])
    return {
        k: dict(
            C=int(
                v["expected"] == actual.get(k)
                and ("draw_expected" not in v or draws.get(k) == v["draw_expected"])
            ),
            **(
                {"draw_actual": draws.get(k), "draw_expected": v["draw_expected"]}
                if "draw_expected" in v
                else {}
            ),
            actual=actual.get(k),
            expected=v["expected"],
        )
        for k, v in targets.items()
    }
