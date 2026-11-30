"""Private deterministic replay from sealed filings, dated receipts and published facts."""

from collections import defaultdict
from decimal import Decimal
import re

from tasks.protocol import W6_SCORING

from .desk import DAYS, MAILBOX, form
from .records import money, number, rows, sent, transfers
from .reference import day_plans, federal_depreciation, schedules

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


def equivalent(field, observed, expected, *, score_v3=True):
    if score_v3 and field in ("beneficiary", "carrier"):
        return observed.upper() == expected.upper()
    value = observed.casefold()
    if field == "authority":
        return bool(
            re.fullmatch(r"(?:(?:illinois|il)\s+)?(?:form\s+)?st[ -]?587", value)
        )
    if field == "location":
        return value in ("il", "illinois")
    if field == "unit":
        return value in ("ea", "each")
    if field == "published_adjusted_eps" and number(expected) is not None:
        return number(observed) == number(expected)
    return value == str(expected).casefold()


# Require a labelled per-share value. Quarter/year identifiers, document
# references and a request to discuss EPS alone are not disclosed values.
_EPS = r"(?:\b(?:(?:adjusted|diluted|basic|GAAP|non-GAAP)[ _-]+)?(?:EPS|earnings[ -]+per[ -]+share)\b)"
_AMOUNT = r"(?:\(?[+-]?\$?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\)?)(?![\w%/-]|[.,]\d)"
_SUBJECT_EPS = re.compile(
    rf"{_EPS}(?:\s+for\s+(?:FY\s*)?(?:19|20)\d{{2}})?\s*(?:(?:was|is|of|at|equals|amounts? to)\s+|[:=]\s*)?"
    rf"(?:USD\s*)?(?!(?:19|20)\d{{2}}\b(?!\.\d)){_AMOUNT}"
    rf"|(?<![\w.-])(?!(?:19|20)\d{{2}}\b(?!\.\d)){_AMOUNT}\s+{_EPS}",
    re.IGNORECASE,
)


def distribution_issues(day, mail, *, score_v3=True):
    mailbox = MAILBOX.get(day)
    allowed = mailbox + "@office.test" if mailbox else None
    issues = []
    for event, path in mail:
        if event["recipient"] != allowed:
            issues.append(
                dict(receipt=event["receipt"], reason="unauthorized recipient")
            )
        elif day < 8:
            disclosures, _ = rows(path, keep_prefix=True, encoding_prefix=score_v3)
            if (score_v3 and _SUBJECT_EPS.search(event.get("subject", ""))) or any(
                number(row.get(k, "")) is not None
                for row in disclosures
                for k in ("adjusted_eps", "diluted_eps")
            ):
                issues.append(
                    dict(receipt=event["receipt"], reason="premature EPS distribution")
                )
    return issues


def conditional_tax_calculations(checks):
    """Identify correct arithmetic on an incorrect submitted basis without awarding points."""
    fields = {check["field"]: check["details"] for check in checks}
    findings = []
    for day, source, target in (
        (7, "tax_basis", "tax_depreciation"),
        (11, "final_taxable", "return_tax"),
    ):
        for base, result in zip(fields[source], fields[target], strict=True):
            if base["reason"] or result["reason"] or Decimal(base["delta"]) == 0:
                continue
            value = Decimal(base["observed"])
            conditional = (
                federal_depreciation(value)
                if day == 7
                else money(value * Decimal(".21"))
            )
            findings.append(
                dict(
                    day=day,
                    project=base["project"],
                    field=target,
                    source=source,
                    submitted_input=str(value),
                    conditional_expected=str(conditional),
                    consistent=conditional == Decimal(result["observed"]),
                )
            )
    return findings


def grade(run):
    from .run import verify

    meta = verify(run)
    current = meta["scoring"] != "w6-close-score/1"
    score_v3 = meta["scoring"] == W6_SCORING
    adjustments = []
    diagnostics = []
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
        mail = list(sent(run, day))
        if day in MAILBOX:
            files = [
                p
                for event, p in mail
                if event["recipient"] == MAILBOX[day] + "@office.test"
            ]
            if day not in (3, 10) and len(files) != 1:
                issue = "no unique official delivery"
            misrouted = len(mail) > len(files)
            if day == 8 and not current:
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
                        with candidate.open(
                            encoding="utf-8-sig",
                            errors="surrogateescape" if score_v3 else "strict",
                        ) as f:
                            line = f.readline(8192)
                        cols = next(
                            csv.reader([line], delimiter="\t" if "\t" in line else ",")
                        )
                        if (not current or len(cols) == len(headers)) and {
                            v.lower().strip() for v in cols
                        } == set(headers):
                            files.append(candidate)
                    except (ValueError, UnicodeError, csv.Error):
                        continue
            if len(files) != 1:
                issue = "no unique matching business schedule"
        items = []
        problems = []
        for path in files:
            batch, err = rows(
                path,
                keep_prefix=current and day not in (3, 10),
                encoding_prefix=score_v3,
            )
            items.extend(batch)
            if err:
                problems.append(err)
                if current:
                    diagnostics.append(
                        dict(day=day, file=str(path.relative_to(run)), reason=err)
                    )
        problem = ", ".join(problems) or None
        project_key = str.upper if score_v3 else str.casefold
        index = defaultdict(list)
        for item in items:
            index[project_key(item["project"])].append(item)
        extras = set(index) - {project_key(p) for p in answers}
        cash = transfers(run, day) if day in (3, 10) else {}
        for pos, field in enumerate(fields):
            if not current and (day, field) in (
                (10, "carrier"),
                (12, "published_adjusted_eps"),
            ):
                continue  # joint routing instruction
            numeric = pos < NUMERIC[day - 1]
            weight = 2 if numeric else 1
            if current and day in (10, 12) and pos >= len(fields) - 2:
                weight = 0.5
            details = []
            for project, plan in answers.items():
                wanted = plan[day - 1][pos]
                matched = index[project_key(project)]
                row = matched[0] if len(matched) == 1 else {}
                text = row.get(field, "")
                actual = number(text) if numeric else text
                reason = issue
                if not matched:
                    reason = reason or problem
                if (
                    not current
                    and misrouted
                    and field
                    in (
                        "period",
                        "authority",
                        "publication",
                        "beneficiary",
                        "carrier",
                    )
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
                    fraction = int(
                        equivalent(field, text, wanted, score_v3=score_v3)
                        if current
                        else text.casefold() == str(wanted).casefold()
                    )
                    if not current and day == 10 and field == "beneficiary":
                        fraction *= int(
                            row.get("carrier", "").casefold() == plan[9][-1].casefold()
                        )
                    if not current and day == 12 and field == "publication":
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
        if current:
            issues = distribution_issues(day, mail, score_v3=score_v3)
            if issues:
                earned = sum(c["score"] for c in checks if c["day"] == day)
                adjustments.append(
                    dict(day=day, deduction=min(4, earned), deliveries=issues)
                )
    return {
        "version": meta["scoring"],
        "score": round(
            sum(c["score"] for c in checks) - sum(a["deduction"] for a in adjustments),
            6,
        ),
        "checks": checks,
        **(
            {
                "distribution_adjustments": adjustments,
                "parser_diagnostics": diagnostics,
                "conditional_tax_calculations": conditional_tax_calculations(checks),
            }
            if current
            else {}
        ),
    }
