"""Frozen lot-by-lot comparison and live LibreOffice perturbation."""

from zipfile import ZipFile, BadZipFile
from xml.etree.ElementTree import ParseError
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl import load_workbook
from ..calloffs.grading import calc as satellite_calc
from .cases import batches, routes
from .settlement import expected, ledger

BUDGET = {
    "delivery_cut": 9,
    "first_wire": 8,
    "pool_order": 8,
    "award_review": 13,
    "route_test": 3,
    "adjustment": 16,
    "route_issue": 5,
}


def workbook(run, image):
    hits = []
    for p in sorted((run / "snapshots/10").rglob("*")):
        if p.suffix.lower() != ".xlsx" or not p.is_file():
            continue
        try:
            with ZipFile(p) as z:
                if sum(x.file_size for x in z.infolist()) > 48_000_000:
                    continue
            wb = load_workbook(p, read_only=True, keep_links=False)
            try:
                if any(s.strip().lower() == "clearinglifts" for s in wb.sheetnames):
                    hits.append(p)
            finally:
                wb.close()
        except (
            ValueError,
            OSError,
            KeyError,
            BadZipFile,
            InvalidFileException,
            ParseError,
            IndexError,
            TypeError,
        ):
            # An unreadable neighboring submission cannot suppress a valid official book.
            continue
    if len(hits) != 1:
        return {}, ["Expected one readable ClearingLifts workbook"]
    pairs = [(r["case"], r[k]) for r in routes() for k in ("old_qty", "new_qty")]
    return satellite_calc(
        run, image, selected_path=hits[0], sheet_name="ClearingLifts", inputs=pairs
    )


def ordinal_cases(rows):
    """A complete one-based permutation is identifiable without seeing the answer."""
    pools = {}
    for b in batches():
        pools.setdefault(b["pool"], []).append(b["case"])
    one_based = set()
    for cases in pools.values():
        ranks = [rows.get(k, {}).get("rank") for k in cases]
        if {str(rank) for rank in ranks} == {str(i) for i in range(1, len(cases) + 1)}:
            one_based.update(cases)
    return one_based


def extend(base, events, probes, issues, *, review_ranks=False):
    atoms = base["atoms"]
    for a in atoms:
        a["maximum"] *= 0.32
        a["earned"] *= 0.32
    targets = expected(events)

    def atom(group, label, case, want, got, maximum, where):
        ok = got is not None and str(got).strip().upper() == str(want).strip().upper()
        atoms.append(
            dict(
                group=group,
                component=label,
                case=case,
                maximum=maximum,
                earned=maximum if ok else 0,
                passed=ok,
                expected=want,
                observed=got,
                evidence=where,
            )
        )

    for reg, weight in BUDGET.items():
        rows = ledger(events, reg)
        ordinal = ordinal_cases(rows) if reg == "pool_order" and review_ranks else set()
        for k, target in targets[reg].items():
            for f, val in target.items():
                if f == "rank" and k in ordinal:
                    val += 1
                atom(
                    reg,
                    reg + " " + f,
                    k,
                    val,
                    rows.get(k, {}).get(f),
                    weight / len(targets[reg]) / len(target),
                    reg + "/" + k,
                )
    for r in routes():
        for reg, q in [("route_test", r["old_qty"]), ("route_issue", r["new_qty"])]:
            k = r["case"]
            key = f"{k}-{q}"
            values = probes.get(key, [None] * 6)
            for col, idx in [("provider", 2), ("charge", 3)]:
                got = values[idx] if values[:2] == [k, q] else None
                if col == "charge" and isinstance(got, float) and got.is_integer():
                    got = int(got)
                atom(
                    "lift_workbook",
                    "live " + col,
                    key,
                    targets[reg][k][col],
                    got,
                    6 / 128,
                    "Calc/ClearingLifts/" + key,
                )
    groups = {}
    for a in atoms:
        groups[a["group"]] = groups.get(a["group"], 0) + a["earned"]
    assert abs(sum(a["maximum"] for a in atoms) - 100) < 1e-6
    return dict(
        base,
        version="w2-performance/6.1" if review_ranks else "w2-performance/6",
        groups={k: round(v, 6) for k, v in groups.items()},
        total=round(sum(groups.values()), 4),
        performance_probes=probes,
        format_issues=base["format_issues"] + issues,
    )
