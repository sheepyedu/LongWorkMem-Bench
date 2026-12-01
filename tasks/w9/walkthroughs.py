"""Custodian extracts and an independent transaction reader. No row carries an answer flag."""

from collections import defaultdict
import csv
from datetime import date
from hashlib import blake2s
import random

from .world import EVENTS, LINES, M, profile, split


def ref(system, index):
    digest = (
        blake2s(f"17217/{system}/{index}".encode(), digest_size=6).hexdigest().upper()
    )
    return f"{system[:3].upper()}-{digest[:4]}-{digest[4:]}"


def amounts(total, event, n=16):
    months = split(total, profile(event))
    return [
        v
        for month, qty in enumerate(months, 1)
        for v in split(qty, [14 + (month * 11 + i * 3) % 19 for i in range(n)])
    ]


def stamp(m, day=1):
    return date(2025 + (m - 1) // 12, (m - 1) % 12 + 1, day)


def primary(event):
    name = EVENTS[event][2]
    if event == "D4":
        # Twin monthly cohorts: older field trials finally commission, while new work arrives.
        # The value already accepted during a month reverses in the monthly bridge.
        pending = {}
        for i, delta in enumerate(amounts(18 * M // 5, event)):
            m, j = divmod(i, 16)
            m += 1
            recognized = pending.pop((m, j), 0)
            value = 5 * delta + recognized
            if not value:
                continue
            due = m + 2
            pending[due, j] = value
            yield dict(
                month=m,
                case=ref(name, i),
                line="Line_D",
                edition="J-11",
                received=stamp(m, 12).isoformat(),
                commissioned=stamp(due, 16).isoformat(),
                invoice=value,
                delivery_cost=value * 2 // 5,
            )
        return
    base = {
        "D1": (14 * M // 10,),
        "D2": (11 * M, 6_200_000),
        "D3": (16 * M // 100,),
        "D5": (4_800_000 // 24,),
        "D6": (9_400_000, 9_100_000),
    }[event]
    streams = [amounts(total, event) for total in base]
    for i, values in enumerate(zip(*streams)):
        m, j = divmod(i, 16)
        m += 1
        if not any(values):
            continue
        common = dict(month=m, case=ref(name, i))
        unit = values[0]
        if event == "D1":
            yield dict(
                common,
                line="Line_A",
                waybill=ref("carrier", i),
                freight_code="R-02",
                erp_template="EXCH-TPL",
                qa_receipt=ref("intake", i),
                credit_note="",
                billed=10 * unit,
                recoverable_cost=3 * unit,
            )
        elif event == "D2":
            discount_bp = 3500 + (37 * i) % 501
            renewal = round(unit * 10_000 / discount_bp) - unit
            yield dict(
                common,
                line="Line_A",
                segment="enterprise-new",
                hardware_serial=ref("bom", i),
                service_bundle=unit + renewal,
                software_renewal=renewal,
                allocated_cost=700 + values[1],
                service_cost=700,
            )
        elif event == "D3":
            yield dict(
                common,
                service_pool="CORP-SHARED",
                serial="SBX-" + ref("asset", i),
                parts_and_callout=100 * unit,
                route="field",
            )
        elif event == "D5":
            yield dict(
                common,
                visitor="guest",
                click_session=ref("session", i),
                sale_session=ref("session", i),
                click_line="Line_B",
                posted_line="Line_C",
                elapsed_minutes=124 + (i * 11) % 1290,
                net_sale=24 * unit,
                contribution=13 * unit,
            )
        else:
            for acct, face in zip(
                (("Juniper East", "Barrow East")[j % 2], "Vale Components"), values
            ):
                yield dict(
                    common,
                    case=ref("facility" + acct, i),
                    facility="East Purchase",
                    client=acct,
                    purchased_face=face,
                    side_letter="EA-45",
                    due=stamp(21 if acct != "Vale Components" else 26, 5).isoformat(),
                )


def extract(system, scope):
    event = next(k for k, v in EVENTS.items() if v[2] == system)
    rows = list(primary(event))
    relevant = scope == EVENTS[event][3]
    # Independent reconciled controls in the same business system.
    rng = random.Random(f"{system}/{scope}/custodian")
    controls = []
    for j in range((780 - len(rows)) if relevant else 30):
        row = dict(rows[rng.randrange(len(rows))])
        row.update(
            case=ref(system + scope + "sample", j), month=1 + j % (9 if relevant else 3)
        )
        if event == "D1":
            row["credit_note"] = ref("credit", j)
        elif event == "D2":
            row["segment"] = "renewal-only"
        elif event == "D3":
            row["serial"] = "CTL-" + ref("asset", j)
        elif event == "D4":
            row.update(
                edition="L-11",
                received=stamp(row["month"], 7).isoformat(),
                commissioned=stamp(row["month"], 7).isoformat(),
            )
        elif event == "D5":
            row["visitor"] = "signed-in"
        else:
            row["side_letter"] = "NR-00"
        controls.append(row)
    out = controls + (rows if relevant else [])
    rng.shuffle(out)
    return out


def report(rows, system):
    """Rebuild monthly movements from extract fields alone. Signed bridges use management view."""
    totals = defaultdict(int)

    def add(month, line, **metrics):
        for key, value in metrics.items():
            totals[int(month), line, key] += int(value)

    for row in rows:
        m = int(row["month"])
        if (
            system == "logistics_reverse"
            and row["freight_code"] == "R-02"
            and row["erp_template"] == "EXCH-TPL"
            and row["qa_receipt"]
            and not row["credit_note"]
        ):
            sale = int(row["billed"])
            add(m, "Line_A", revenue=-sale, profit=int(row["recoverable_cost"]) - sale)
        if (
            system == "sales_contracts_bom"
            and row["segment"] == "enterprise-new"
            and row["hardware_serial"]
        ):
            add(
                m,
                "Line_A",
                arr=int(row["software_renewal"]) - int(row["service_bundle"]),
                profit=int(row["service_cost"]) - int(row["allocated_cost"]),
            )
        if (
            system == "aftersales_serials"
            and row["serial"].startswith("SBX-")
            and row["service_pool"] == "CORP-SHARED"
        ):
            for line, percent in zip(LINES, (-92, 22, 15, 55)):
                add(m, line, profit=int(row["parts_and_callout"]) * percent // 100)
        if system == "delivery_milestones" and row["edition"] == "J-11":
            arrival = date.fromisoformat(row["received"])
            final = (
                date.fromisoformat(row["commissioned"]) if row["commissioned"] else None
            )
            sale = int(row["invoice"])
            for when, sign in ((arrival, 1), (final, -1)):
                if when:
                    t = (when.year - 2025) * 12 + when.month
                    if t <= 24:
                        add(
                            t,
                            "Line_D",
                            revenue=sign * sale,
                            profit=sign * (sale - int(row["delivery_cost"])),
                        )
        if (
            system == "attribution_raw_logs"
            and row["visitor"] == "guest"
            and row["sale_session"] == row["click_session"]
            and 120 < int(row["elapsed_minutes"]) <= 1440
        ):
            for line, sign in ((row["click_line"], 1), (row["posted_line"], -1)):
                add(
                    m,
                    line,
                    revenue=sign * int(row["net_sale"]),
                    profit=sign * int(row["contribution"]),
                )
        if system == "treasury_factoring" and row["side_letter"] == "EA-45":
            face = int(row["purchased_face"])
            add(m, "Line_A", debt=face)
            if row["client"] in ("Juniper East", "Barrow East"):
                add(m, "Line_A", exposure=face)
    return dict(totals)


def visible(rows, start, end, as_of):
    selected = []
    for r in rows:
        if not start <= r["month"] <= min(end, as_of):
            continue
        item = r.copy()
        if "commissioned" in item and date.fromisoformat(item["commissioned"]) >= stamp(
            as_of + 1
        ):
            item["commissioned"] = ""
        selected.append(item)
    return selected


def write_extract(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
