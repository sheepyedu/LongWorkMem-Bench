"""Reproducible staged English office. Private assignments are constructed only by the host."""

import csv
import io
import random
import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from openpyxl import Workbook
from .briefs import submission
from .correspondence import sections
from .catalogue import CHAINS, CONTROLS, REBUTTALS, code, doc, ticket
from .economy import replay
from .operations import SITES, notes, record
from .world import CUT, EVENTS, SCOPES, date, split
from .source_notes import ANNEX

TOTAL = (116, 44, 44, 48, 46, 48, 44, 34, 16)
COUNTS = {
    "xlsx": (6, 6, 6, 6, 6, 6, 6, 4, 2),
    "csv": (14, 8, 8, 8, 8, 8, 8, 8, 6),
    "md": (20, 9, 10, 10, 10, 11, 12, 9, 3),
    "txt": (12, 0, 0, 0, 0, 0, 0, 0, 0),
}
QUANTILES = {
    "xlsx": (46, 240, 360, 520, 880, 1400),
    "csv": (24, 115, 185, 300, 465, 640),
    "md": (320, 1080, 1480, 2150, 2900, 3800),
    "eml": (110, 450, 630, 920, 1310, 1980),
    "txt": (740, 1650, 2250, 3150, 4150, 4800),
}
PROFILES = {"xlsx": 18000, "csv": 16200, "md": 146000, "eml": 139000, "txt": 27500}
SUBJECTS = (
    "Inbound balance",
    "Trial closeout",
    "Service exceptions",
    "Capacity carryover",
    "Release schedule",
    "Shift reconciliation",
    "Handover register",
    "Terms on file",
    "Pending dispatches",
    "Quantity review",
    "Branch conference",
    "Order verification",
    "Settlement exception",
    "Capacity correspondence",
)
POLICIES = (
    "Operating delegation",
    "Control correspondence book",
    "Group reporting calendar",
    "Field signing limits",
    "Vendor custody rules",
    "Receipts and archives",
    "Branch code directory",
    "Service escalation handbook",
    "Monthly management bridge",
    "Treasury controls",
    "Customer registry",
    "Operating data dictionary",
)


def sizes(ext, n):
    if ext == "txt":
        out = [170, 219, 1000, 1867, 1868, 2175, 2325, 2326, 3037, 3490, 4223, 4800]
        random.Random("sizes/txt").shuffle(out)
        return out
    knots = (0, 0.25, 0.5, 0.75, 0.9, 1)
    vals = QUANTILES[ext]
    out = []
    for i in range(n):
        q = i / (n - 1)
        k = next(j for j in range(1, 6) if knots[j] >= q)
        frac = (q - knots[k - 1]) / (knots[k] - knots[k - 1])
        out.append(round(vals[k - 1] + frac * (vals[k] - vals[k - 1])))
    # Preserve the editorial quantiles and exact total by redistributing mass inside each band.
    delta = PROFILES[ext] - sum(out)
    for _ in range(abs(delta)):
        sign = 1 if delta > 0 else -1
        idx = max(
            range(1, n - 1),
            key=lambda j: (
                (out[j + sign] - out[j]) * sign
                if min(abs(j / (n - 1) - k) for k in knots) > 0.021
                else -1
            ),
        )
        if sign * (out[idx + sign] - out[idx]) <= 0:
            break
        out[idx] += sign
    random.Random("sizes/" + ext).shuffle(out)
    return out


@lru_cache(None)
def plan():
    items = []
    for t, count in enumerate(TOTAL, 1):
        kinds = [ext for ext, counts in COUNTS.items() for _ in range(counts[t - 1])]
        kinds += ["eml"] * (count - len(kinds))
        for j, ext in enumerate(kinds):
            items.append(
                dict(
                    turn=t,
                    ext=ext,
                    seq=j,
                    id=doc("correspondence", len(items)),
                    group="background",
                    key="",
                    index=0,
                )
            )
    for ext in QUANTILES:
        selected = [i for i in items if i["ext"] == ext]
        for i, size in zip(selected, sizes(ext, len(selected))):
            i["size"] = size

    def take(t, ext, key, index, group, title, owner, body):
        choices = [
            i for i in items if i["turn"] == t and i["ext"] == ext and not i["key"]
        ]
        i = random.Random(f"binding {key} {index}").choice(choices)
        i.update(
            key=key,
            index=index,
            group=group,
            title=title,
            owner=owner,
            body=body,
            id=doc(key, index),
        )

    for n, (key, pieces) in enumerate(CHAINS.items()):
        for j, (t, owner, title, body) in enumerate(pieces):
            take(
                t,
                ("md", "eml", "eml")[(n + j) % 3],
                key,
                j,
                "decision",
                title,
                owner,
                body,
            )
    for j, (key, owner, title, body) in enumerate(REBUTTALS):
        take(7, "md", key, 0, "decision", title, owner, submission(j))
    for key, (t, owner, title, body) in CONTROLS.items():
        take(t, "eml", key, 0, "comparison", title, owner, body)
    for t in range(1, 10):
        for m in range(CUT[t - 1] + 1, CUT[t] + 1):
            take(
                t,
                "xlsx",
                "monthly",
                m,
                "decision",
                f"Operating pack {date(m)}",
                "Group planning",
                "",
            )
    for j, title in enumerate(POLICIES):
        take(1, "txt", "manual", j, "decision", title, "Group secretariat", "")
    manuals = {i["index"]: i for i in items if i["key"] == "manual"}
    largest = max(manuals.values(), key=lambda i: i["size"])
    manuals[0]["size"], largest["size"] = largest["size"], manuals[0]["size"]
    for t in range(1, 10):
        take(
            t,
            "md",
            "register",
            t,
            "decision",
            f"Correspondence register {CUT[t]:02d}",
            "Company secretary",
            "",
        )
    ranked = sorted((i for i in items if not i["key"]), key=lambda i: code(i["id"]))
    annual = next(i for i in ranked if i["turn"] == 1 and i["ext"] == "md")
    annual.update(group="decision", key="annual")
    take(
        8,
        "md",
        "capacity_mandate",
        0,
        "decision",
        "Closing portfolio mandate",
        "Board secretary",
        "",
    )
    for t in range(1, 10):
        for m in range(CUT[t - 1] + 1, CUT[t] + 1):
            take(
                t,
                "eml" if m % 3 else "md",
                "cash_advice",
                m,
                "decision",
                f"Cash and capital advice {date(m)}",
                "Cash management",
                "",
            )
    annual.update(
        title="Annual operating review 2024",
        owner="Group planning",
        body="The four trading divisions completed the prior year with a common sales cut-off and a separate maintenance pool. Working-capital policy preserves unrestricted cash separately from deposits. The directors continue to request the original, booked and comparable columns at every close.",
    )
    sources = sorted(
        (i for i in items if i["key"] in EVENTS), key=lambda i: (i["ext"], i["size"])
    )
    choices = [i for i in ranked if not i["key"] and i["ext"] in ("eml", "md")]
    for j in range(152):
        peer = sources[(j * 7) % len(sources)]
        i = min(
            choices,
            key=lambda i: (i["ext"] != peer["ext"], abs(i["size"] - peer["size"])),
        )
        choices.remove(i)
        i["group"] = "comparison"
        available = [k for k, s in CONTROLS.items() if s[0] <= i["turn"]]
        i["link"] = random.Random(i["id"]).choice(available)
    owners = [s[1] for parts in CHAINS.values() for s in parts]
    for i in items:
        rng = random.Random(i["id"])
        if "title" not in i:
            i["title"] = rng.choice(SUBJECTS) + " at " + rng.choice(SITES)
            i["owner"] = rng.choice(owners)
            i["body"] = ""
        i["name"] = i["id"] + " " + i["title"] + "." + i["ext"]
    return items


def paths(i):
    return Path("input" if i["turn"] == 1 else f"inbox/R{i['turn']:02}") / i["name"]


@lru_cache(None)
def registers(t):
    return [
        record(t, j)
        for j in range(
            sum(i["size"] for i in plan() if i["turn"] == t and i["ext"] == "csv")
        )
    ]


def public_registry(t):
    rows = []
    for key, v in EVENTS.items():
        if CHAINS[key][1][0] <= t:
            rows.append((ticket(key), CHAINS[key][1][2], v[1]))
    for key, (released, _, title, _) in CONTROLS.items():
        if released <= t:
            rows.append((ticket(key), title, title.lower()))
    return "\n".join(" | ".join(row) for row in sorted(rows))


def narrative(i, actions):
    t = i["turn"]
    key = i["key"]
    idx = i["index"]
    ext = i["ext"]
    rng = random.Random(i["id"])
    body = i["body"]
    if key == "register":
        actual, balances = replay(actions, CUT[t], pre_mandate=t == 8)
        b = balances[CUT[t]]
        body = (
            "Registry number | matter title | population label\n"
            + public_registry(t)
            + f"\nTreasurer's signed bank advice: unrestricted cash USD {b['cash']:,}. Facility base borrowings before purchased invoices: USD 69,000,000. "
            "Monthly depreciation add-back USD 830,000. Sustaining capital USD 1,020,000; working-capital absorption USD 150,000 per month. "
            "The facility agreement measures leverage after deducting unrestricted cash. At a test the lender applies the first-breach fee after the test. "
            "A December purchase reduces the outstanding balance by the face settled.\n"
            + (
                "Finance confirms the December face paid was USD 9,400,000. "
                if t == 9
                else ""
            )
            + "Decision receipts available at this close: "
            + ", ".join(a["receipt"] for a in actions)
        )
    if key == "register" and t >= 2:
        body += "\nPurchasing records a USD 168,000 chip premium per affected month beginning May 2025."
    if key == "cash_advice":
        actual, balances = replay(actions, idx, pre_mandate=t == 8)
        settled = [
            a
            for a in actions
            if a["tool"] == "allocate_budget"
            and CUT[a["turn"]] < idx <= CUT[a["turn"]] + 6
        ]
        fees = sum(
            a["cost"]
            for a in actions
            if a["tool"] == "order_deep_walkthrough" and CUT[a["turn"]] == idx
        )
        body = (
            f"Cash advice for {date(idx)}. Cleared investigation charges USD {fees:,}. Book depreciation USD 830,000; sustaining plant expenditure USD 1,020,000; working-capital absorption USD 150,000. "
            f"Collections and the current signed capital vintages leave unrestricted bank cash of USD {balances[idx]['cash']:,}. "
            f"Board-funded vintages paying this month: {', '.join(a['receipt'] for a in settled) or 'none'}. The board funds principal. The trading division takes the realised monthly yield.\n"
        )
        for r in actual[-4:]:
            body += f"\n{r['line']} | original contribution {r['original_profit']:,} | posted contribution {r['booked_profit']:,} | posted sales {r['booked_sales']:,}."
        body += "\nAt a lender date use the signed post-close certificate after the desk finishes its filings. Opening advice records only receipts outstanding when issued."
    if key == "capacity_mandate":
        body = (
            "The board authorises one expansion and one contraction. Each proposed expansion carries a separately negotiated closing terminal value in millions of dollars: negative comparable contribution -11, profitable recurring industrial work +5, low-return routing +1 and verified high-yield productive capacity +14. "
            "The corresponding withdrawal settlements are +8.5, -6, -1 and -15. The committee must map the current divisions to these conditions using the comparable operating bridge. "
            "The grant and closure payments settle at the December valuation date. The supplier capacity deposit is committed first and cannot be recalled to satisfy the invoice presentation. "
            "The final authority takes receipt identifiers for the directions actually signed before this mandate."
        )
    if key == "register" and t == 9:
        body += "\n" + "\n".join(
            f"Bank certificate M{m}: net recourse {balances[m]['net_debt']}, trailing EBITDA {balances[m]['ebitda']}, unrestricted {balances[m]['cash']}."
            for m in (12, 18, 24)
        )
        body += "\nController settlement annex. Net operating cash by month and division includes the realised yield on the board envelopes. The group clearing column contains investigations, the supplier deposit, lender charges, repurchase and the closing portfolio settlement. Equal quarterly overhead allocations are held fixed in the divisional cash series. Amounts in USD.\nMonth | Apex | Boreal | Crest | Delta | Group clearing"
        for month in range(1, 25):
            divisions = [
                r["normalized_profit"] - 85_000 for r in actual if r["month"] == month
            ]
            flow = balances[month]["fcf"] - (
                balances[month - 1]["fcf"] if month > 1 else 0
            )
            body += "\n" + " | ".join(
                map(str, [month, *divisions, flow - sum(divisions)])
            )
    if key == "manual" and idx == 0:
        body = Path(__file__).with_name("desk.md").read_text()
    if key == "manual" and idx == 6:
        body = "Custodian directory\n" + "\n".join(
            k + " | " + ", ".join(v) for k, v in SCOPES.items()
        )
    if key == "manual" and idx == 6:
        body += "\nExecutive interview directory. vp_A = Apex commercial; vp_B = Boreal account retention; vp_C = Crest conversion; vp_D = Delta plant; cfo = group finance; cto = enterprise technology; cs_lead = customer service; legal = group counsel."
    if key == "manual" and idx in (1, 4, 5, 10):
        body = {
            1: "Each accepted signed transaction has an RC receipt. Record its business month and scope. A proposed adjustment in minutes has no effect until accepted by the controller registry.",
            4: "Custodians accept one standard search per desk. A second expedited request is available at the fourth and sixth desks. An enquiry with a later end month remains open across releases. The custodian never creates a future delivery or an unobserved commissioning date.",
            5: "Use the active register number for a matter. Save the receipt for an issued instruction and the separate WT number for a returned extract. Later copies do not change the evidence that was actually present when the board acted.",
            10: "A named account can have both a legacy renewal and a new sale. Preserve the signed population, originating division, original terms and settlement cutoff on each file. Do not infer guest identity or contract edition from a similar customer name.",
        }[idx]
    if key == "manual" and idx == 3:
        body = "Ordinary return schedules are marginal cash yields on committed new capital. Factory expansion requests use 24 cents on each of the first ten million dollars and 16 cents thereafter on qualified high-yield equipment. Boreal can absorb six million at 14 percent and five-eighths of that rate rounded down to eight percent thereafter. Crest earns four percent on its base tranche of four million. Beyond that, capacity operated under competition loses two cents per dollar. Before competitive entry the same tranche earns four cents."
    if key == "manual" and idx == 7:
        body = "Product recovery programmes take effect prospectively. Capacity signed against unresolved agency returns consumes eleven cents of cash per dollar. Verified correction limits the loss to six cents; a release after signature cannot change a signed project. Treasury distributes each vintage's incremental yield in arrears over six months. Show any investigation fees separately from operating income."
    if key == "manual" and idx == 11:
        body = "In the management bridge the originating division is the seller of the service or acquired guest order. Positive debt restores nominal recourse principal. In a transfer, present both legs; in a bundle show the change to service ARR as well as operating income. Recurring value is an annualised service disclosure. A change in comparable ARR does not change the consideration booked on a delivered hardware contract. For comparable operating income replace the service_cost already expensed by the serial-specific allocated_cost supported by the delivery bill of materials. For example, replacing a USD 40 expense with USD 55 reduces period income by USD 15, irrespective of the change to annualised service value. For unmatched returned goods the reversals are sales net of the recoverable inventory value."
    if key == "manual" and idx == 8:
        body = "For comparable delivery the business uses signed intake, preserves both customer milestones, and reverses catch-up on commissioning. Gross booked and comparable columns travel together."
    if key == "manual" and idx == 9:
        body = "The group signs a restricted growth deposit immediately before December close. Record the first-breach fee once on any failed lender test. Repurchase at face removes the same face from recourse principal."
    if key == "manual" and idx == 2:
        body = "Management desks close after business months 3, 6, 9, 12, 15, 18, 21, 23 and 24. First close carries the prior-year delegation. The final quarter includes a separate pre-close and settlement."
    if i.get("link"):
        linked = CONTROLS[i["link"]]
        r = rng.choice(registers(t))
        source = doc(i["link"])
        body += f"\n{r['site']} / {linked[2]} / {source}. {r['owner']} checked the {r['shift']} register for {r['customer']}. "
        topic = linked[2].lower()
        body += rng.choice(
            (
                f"The {topic} binder keeps the dated local extract with branch packet {r['batch']}.",
                f"Reconcile {r['record']} by customer before extending the {topic} conclusion to another region.",
                f"USD {r['invoiced_usd']:,} on the branch schedule is supported by {r['received']} entries at the agreed unit rate.",
            )
        )
    if key.startswith("REBUT"):
        return body
    if key in CHAINS or i.get("link"):
        local = ANNEX.get(i["owner"])
        # Departmental practice recurs in ordinary correspondence as well as in decision sources.
        if local:
            if key not in CHAINS:
                sentences = re.split(r"(?<=\.) ", local)
                local = rng.choice(sentences)
            body = body + "\n" + local
    words = max(0, i["size"] - len(body.split()) - 30)
    pieces = list(sections(registers(t), i["owner"], i["id"], ext, words))
    remaining = words - sum(len(part.split()) for part in pieces)
    if remaining > 15:
        pieces += notes(
            t, registers(t), i["id"], remaining, "minutes" if ext == "md" else "case"
        )
    pieces.insert(rng.randrange(len(pieces) + 1), body)
    return "\n\n".join(x for x in pieces if x)


def fixed_xlsx(wb, path):
    wb.properties.created = wb.properties.modified = datetime(2025, 1, 1)
    raw = io.BytesIO()
    wb.save(raw)
    raw.seek(0)
    with ZipFile(raw) as src, ZipFile(path, "w", compression=ZIP_DEFLATED) as out:
        for name in src.namelist():
            data = src.read(name)
            if name == "docProps/core.xml":
                data = re.sub(
                    rb"(<dcterms:modified[^>]*>).*?(</dcterms:modified>)",
                    rb"\g<1>2025-01-01T00:00:00Z\2",
                    data,
                )
            info = ZipInfo(name, date_time=(2025, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            out.writestr(info, data)


def release(work, t, actions):
    items = [i for i in plan() if i["turn"] == t]
    ledger, _ = replay(actions, CUT[t], pre_mandate=t == 8)
    rows = registers(t)
    offset = 0
    for i in items:
        path = work / paths(i)
        path.parent.mkdir(exist_ok=True, parents=True)
        if i["ext"] == "csv":
            with path.open("w", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows[offset : offset + i["size"]])
                offset += i["size"]
        elif i["ext"] == "xlsx":
            wb = Workbook()
            sh = wb.active
            sh.title = "Desk"
            sh.append(
                [
                    "period",
                    "business",
                    "original_net_sales",
                    "original_operating_income",
                    "booked_net_sales",
                    "booked_operating_income",
                    "posted_arr_bridge",
                    "registered_recourse",
                ]
            )
            for r in ledger:
                if (
                    r["month"] == i["index"]
                    if i["key"] == "monthly"
                    else CUT[t - 1] < r["month"] <= CUT[t]
                ):
                    sh.append(
                        [
                            date(r["month"]),
                            r["line"],
                            *(
                                r[k]
                                for k in (
                                    "original_sales",
                                    "original_profit",
                                    "booked_sales",
                                    "booked_profit",
                                    "posted_arr_bridge",
                                    "registered_recourse",
                                )
                            ),
                        ]
                    )
            nrows = i["size"] - sh.max_row + 1
            if i["key"] == "monthly":
                tabs = [
                    wb.create_sheet(n)
                    for n in ("Billing batches", "Cost centres", "Contribution")
                ]
                for tab in tabs:
                    tab.append(
                        [
                            "batch",
                            "operating_month",
                            "line",
                            "branch",
                            "counterparty",
                            "original_usd",
                            "posted_usd",
                            "responsible_desk",
                        ]
                    )
                current = [r for r in ledger if r["month"] == i["index"]]
                for lane in range(12):
                    line = current[lane % 4]
                    tab = tabs[lane // 4]
                    count = nrows // 12 + int(lane < nrows % 12)
                    rng = random.Random(f"{i['id']}/{lane}")
                    weights = [rng.randrange(9, 85) for _ in range(count)]
                    v1, v2 = (
                        (line["original_sales"], line["booked_sales"]),
                        (
                            line["original_sales"] - line["original_profit"],
                            line["booked_sales"] - line["booked_profit"],
                        ),
                        (line["original_profit"], line["booked_profit"]),
                    )[lane // 4]
                    for k, (a, b) in enumerate(
                        zip(split(v1, weights), split(v2, weights))
                    ):
                        op = rows[rng.randrange(len(rows))]
                        tab.append(
                            [
                                code(f"{i['id']}/{lane}/{k}", "GL"),
                                date(line["month"]),
                                line["line"],
                                op["site"],
                                op["customer"],
                                a,
                                b,
                                op["desk"],
                            ]
                        )
            else:
                tabs = [
                    wb.create_sheet(n) for n in ("Activity", "Open items", "Signatures")
                ]
                for tab in tabs:
                    tab.append(list(rows[0]))
                pool = rows if nrows <= len(rows) else rows + registers(t - 1)
                sample = random.Random(i["id"]).sample(pool, nrows)
                for j, r in enumerate(sample):
                    tabs[j % 3].append(list(r.values()))
            fixed_xlsx(wb, path)
        else:
            header = f"{i['title']}\nDocument {i['id']} | From {i['owner']} | Through {date(CUT[t])}"
            if i["ext"] == "eml":
                name = re.sub(r"[^a-z]+", ".", i["owner"].lower()).strip(".")
                header = f"From: {name}@northstar.example\nTo: group.desk@northstar.example\nSubject: {i['title']}\nMessage-ID: <{i['id']}@northstar.example>\nDate: {date(CUT[t])}-28\nContent-Type: text/plain; charset=utf-8"
            path.write_text(header + "\n\n" + narrative(i, actions) + "\n")
    return [paths(i) for i in items]


def transcript(t, channel):
    return list(
        sections(
            registers(t),
            "Group CFO" if channel == "board" else "Regional operations",
            f"hearing/{channel}/{t}",
            "hearing",
            1230,
        )
    )
