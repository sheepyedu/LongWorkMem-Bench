"""Private deterministic replay from sealed filings, dated receipts and published facts."""

from collections import defaultdict
from decimal import Decimal

from tasks.protocol import W6_SCORING

from .desk import DAYS, MAILBOX, form
from .records import number, rows, sent, transfers
from .reference import day_plans, schedules

NUMERIC = (3, 4, 3, 4, 3, 3, 4, 4, 3, 3, 3, 3)
# Continuous partial credit bands in business units. No cross-project netting.
BANDS = {
    "opening_cash": 1000,
    "cleared_progress": 200,
    "allocated_credit": 30,
    "accepted_units": 10,
    "coated_units": 5,
    "merchandise": 1000,
    "freight": 50,
    "retained": 100,
    "line_a_cost": 1500,
    "line_b_cip": 1500,
    "training_expense": 50,
    "book_depreciation": 20,
    "closing_units": 10,
    "unrealized_profit": 400,
    "reversal": 100,
    "rebate_accrual": 100,
    "warranty_closing": 250,
    "net_revenue": 1000,
    "tax_basis": 1500,
    "tax_depreciation": 700,
    "current_federal": 250,
    "deferred_expense": 100,
    "operating_income": 1000,
    "net_income": 1000,
    "diluted_eps": ".05",
    "adjusted_eps": ".05",
    "group_revenue": 1000,
    "cash_capex": 400,
    "use_tax": 50,
    "new_acceptance": 3,
    "final_taxable": 500,
    "return_tax": 100,
    "provision_delta": 40,
    "original_vendor_wire": 500,
    "closing_vendor_cash": 500,
    "still_held": 3,
}


def grade(run):
    from .run import verify

    verify(run)
    plans = schedules(run)
    checks = []
    for day in DAYS:
        answers = day_plans(plans, day)
        filename, headers = form(day)
        fields = headers[1:]
        issue = None
        misrouted = False
        directory = run / "snapshots" / str(day)
        files = [directory / filename]
        if day in MAILBOX:
            mail = list(sent(run, day))
            files = [
                p
                for event, p in mail
                if event["recipient"] == MAILBOX[day] + "@office.test"
            ]
            if day not in (3, 10) and len(files) != 1:
                issue = "no unique official delivery"
            misrouted = len(mail) > len(files)
            if day == 8:
                for previous in range(1, 8):
                    for event, path in sent(run, previous):
                        disclosures, _ = rows(path)
                        if any(
                            number(r.get("adjusted_eps", "")) is not None
                            or number(r.get("diluted_eps", "")) is not None
                            for r in disclosures
                        ):
                            misrouted = True
        elif not files[0].exists():
            # A uniquely identifiable alternate filename is an equivalent business exhibit.
            files = []
            for candidate in sorted(directory.rglob("*")):
                if candidate.is_file() and candidate.suffix.lower() in (".csv", ".tsv"):
                    import csv

                    try:
                        with candidate.open(encoding="utf-8-sig") as f:
                            line = f.readline(8192)
                        cols = next(
                            csv.reader([line], delimiter="\t" if "\t" in line else ",")
                        )
                        if {v.lower().strip() for v in cols} == set(headers):
                            files.append(candidate)
                    except (ValueError, UnicodeError, csv.Error):
                        continue
            if len(files) != 1:
                issue = "no unique matching business schedule"
        items = []
        problems = []
        for path in files:
            batch, err = rows(path)
            items.extend(batch)
            if err:
                problems.append(err)
        problem = ", ".join(problems) or None
        index = defaultdict(list)
        for item in items:
            index[item["project"].casefold()].append(item)
        extras = set(index) - {p.casefold() for p in answers}
        cash = transfers(run, day) if day in (3, 10) else {}
        for pos, field in enumerate(fields):
            if (day, field) in ((10, "carrier"), (12, "published_adjusted_eps")):
                continue  # joint routing instruction
            numeric = pos < NUMERIC[day - 1]
            weight = 2 if numeric else 1
            details = []
            for project, plan in answers.items():
                wanted = plan[day - 1][pos]
                matched = index[project.casefold()]
                row = matched[0] if len(matched) == 1 else {}
                text = row.get(field, "")
                actual = number(text) if numeric else text
                reason = issue
                if not matched:
                    reason = reason or problem
                if misrouted and field in (
                    "period",
                    "authority",
                    "publication",
                    "beneficiary",
                    "carrier",
                ):
                    reason = reason or "unauthorized distribution"
                if not row:
                    reason = reason or "missing or duplicate project"
                if field in (
                    "vendor_wire",
                    "carrier_wire",
                    "vendor_adjustment",
                    "carrier_adjustment",
                ):
                    route = plan[day - 1][
                        fields.index(
                            "carrier" if field.startswith("carrier") else "beneficiary"
                        )
                    ]
                    reason = issue
                    text = "posted"
                    if (project, route) not in cash:
                        reason = reason or "no posting to required account"
                    routes = {
                        plan[day - 1][fields.index(k)]
                        for k in ("beneficiary", "carrier")
                    }
                    if any(p == project and a not in routes for p, a in cash):
                        reason = reason or "payment to unassigned account"
                    actual = cash.get((project, route))
                if actual is None or not text:
                    reason = reason or "missing or invalid value"
                delta = None
                if reason:
                    fraction = 0
                elif numeric:
                    delta = abs(actual - wanted)
                    band = BANDS.get(field)
                    fraction = (
                        max(0, 1 - delta / Decimal(str(band)))
                        if band
                        else int(delta == 0)
                    )
                else:
                    fraction = int(text.casefold() == str(wanted).casefold())
                    if day == 10 and field == "beneficiary":
                        fraction *= int(
                            row.get("carrier", "").casefold() == plan[9][-1].casefold()
                        )
                    if day == 12 and field == "publication":
                        quotation = row.get("published_adjusted_eps", "")
                        original = plan[11][-1]
                        same = (
                            number(quotation) == number(original)
                            if number(original) is not None
                            else quotation.upper() == original
                        )
                        fraction *= int(same)
                details.append(
                    {
                        "project": project,
                        "expected": str(wanted),
                        "observed": str(actual),
                        "delta": str(delta) if delta is not None else None,
                        "fraction": float(fraction),
                        "reason": reason,
                    }
                )
            denominator = len(answers) + len(extras)
            points = weight * sum(d["fraction"] for d in details) / denominator
            checks.append(
                {
                    "day": day,
                    "field": field,
                    "max": weight,
                    "score": points,
                    "details": details,
                    "unexpected_projects": sorted(extras),
                }
            )
    return {
        "version": W6_SCORING,
        "score": round(sum(c["score"] for c in checks), 6),
        "checks": checks,
    }
