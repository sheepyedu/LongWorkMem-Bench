"""Host-only controls, including a full cashier and frozen-filing replay."""

from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.w1.mail import act

from .desk import DAYS, MAILBOX, form, write_csv
from .grade import grade
from .reference import day_plans, schedules
from .run import advance, seal, start


def control(run, revise=None):
    meta = start(run, "reference control")
    # The independent reference needs the complete source ledger. Keep it outside the office.
    with TemporaryDirectory(dir=run.parent) as tmp:
        archive = Path(tmp) / "reference"
        start(archive, "source control")
        for day in DAYS:
            advance(archive, day)
        plan = schedules(archive)
        for day in DAYS:
            advance(run, day)
            if day in (10, 12):
                # Reconstruct conditional obligations from the actual frozen transfers.
                import shutil

                if day == 12:
                    shutil.copytree(run / "mail/8", archive / "mail/8")
                frozen_day = 3 if day == 10 else 10
                shutil.copytree(
                    run / "mail" / str(frozen_day), archive / "mail" / str(frozen_day)
                )
                plan = schedules(archive)
            name, columns = form(day)
            write_csv(
                run / "work/out" / name,
                columns,
                [(p, *values[day - 1]) for p, values in day_plans(plan, day).items()],
            )
            if revise is not None:
                revise(run / "work/out" / name, day)
            if day in MAILBOX:
                act(
                    run,
                    day,
                    "deliver",
                    MAILBOX[day] + "@office.test",
                    "out/" + name,
                    "Authorized close packet",
                    rounds=DAYS,
                )
            seal(run, meta, day, 0)
    result = grade(run)
    return {
        "score": result["score"],
        "checks": len(result["checks"]),
        "maximum": sum(r["max"] for r in result["checks"]),
    }
