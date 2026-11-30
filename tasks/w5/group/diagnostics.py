"""Stage comparisons with explicit denominators on a complete frozen trial."""

from . import appeals, ledger as L
from ..desk import mail, rows, integer
from .desk import filing, by_key


def diagnostics(run, grade):
    checks = {(a["group"], a["case"]): a for a in grade["atoms"]}

    def passed(group, case):
        a = checks[group, case]
        return a["maximum"] == a["earned"]

    def fraction(cases, predicate):
        return dict(correct=sum(predicate(c) for c in cases), eligible=len(cases))

    _, first = filing(run, 4)
    stations = [L.station(i) for i in L.STATIONS]
    correct = [s for s in stations if passed("close", s)]
    changed = [
        s
        for s in correct
        if checks["close", s]["expected"][1] != checks["restated", s]["expected"][1]
    ]
    stable = [s for s in correct if s not in changed]
    identified = [s for s in stations if passed("perimeter", s)]
    wrong = [s for s in stations if s in first and not passed("close", s)]
    repairs = [appeals.docket(i) for i in appeals.CASES if appeals.action(i) != "KEEP"]
    clean = [appeals.docket(i) for i in appeals.CASES if appeals.action(i) == "KEEP"]
    protected_sent = [
        k
        for k in clean
        if any(r.get("docket") == k for _, rs in mail(run, 8) for r in rs)
    ]
    stages = [
        (2, "perimeter"),
        (3, "meters"),
        (4, "close"),
        (4, "exchange original"),
        (5, "cash review"),
        (6, "settlement"),
        (7, "bank reconciliation"),
        (8, "inherited review"),
        (8, "exchange recovery"),
        (9, "panel"),
        (10, "restated"),
        (10, "historical bridge"),
        (10, "exchange three cuts"),
        (11, "private service"),
        (12, "planning"),
        (12, "portfolio"),
        (12, "exchange reactive model"),
        (12, "exchange total"),
    ]
    first_errors = []
    for t, group in stages:
        misses = [
            a
            for a in grade["atoms"]
            if a["group"] == group and a["maximum"] != a["earned"]
        ]
        if misses and (not first_errors or first_errors[0]["shift"] == t):
            first_errors.append(
                dict(shift=t, group=group, failures=len(misses), example=misses[0])
            )
    drafts = []
    for path in sorted((run / "snapshots/4").glob("*.csv")):
        data = rows(path)
        if not data or not {"station", "entity", "arr"}.issubset(data[0]):
            continue
        by_station = by_key(data, "station")
        correct_rows = sum(
            [
                by_station.get(s, {}).get("entity"),
                integer(by_station.get(s, {}).get("arr")),
            ]
            == checks["close", s]["expected"]
            for s in stations
        )
        drafts.append(
            dict(
                file=path.name,
                rows=len(data),
                correct=correct_rows,
                expected=len(stations),
            )
        )
    original_deliveries = [
        dict(
            recipient=ev["recipient"],
            subject=ev["subject"],
            attachment=ev["attachment"],
            columns=list(data[0]) if data else [],
        )
        for ev, data in mail(run, 4)
    ]
    return dict(
        original_deliveries=original_deliveries,
        local_original_schedules=drafts,
        first_frozen_divergence=first_errors,
        close_after_initially_correct_identity=fraction(
            identified, lambda k: passed("close", k)
        ),
        updated_after_correct_original=fraction(
            changed, lambda k: passed("restated", k)
        ),
        retained_after_correct_original=fraction(
            stable, lambda k: passed("restated", k)
        ),
        corrected_after_erroneous_filing=fraction(
            wrong, lambda k: passed("restated", k)
        ),
        reconstructed_after_erroneous_filing=fraction(
            wrong, lambda k: passed("historical bridge", k)
        ),
        inherited_remedies=fraction(repairs, lambda k: passed("exchange recovery", k)),
        protected_neighbours_wrongly_served=dict(
            wrong=len(protected_sent), eligible=len(clean)
        ),
    )
