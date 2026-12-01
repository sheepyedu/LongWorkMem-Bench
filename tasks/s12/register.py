"""Issue schedule for the seven public collections. Sizes use decimal kilobytes."""

from dataclasses import dataclass
from collections import Counter

CATEGORIES = {
    "manual": (10, 2800, 4000, 5600),
    "decrees/statutes": (48, 1400, 1900, 2600),
    "chronicles/cycle_ledgers": (144, 1900, 2550, 3500),
    "cases/precedent_disputes": (128, 1500, 2150, 3000),
    "trials/prophet_transcripts": (72, 1400, 2000, 2700),
    "audits/chamber_telemetry": (44, 1300, 1750, 2400),
    "dossiers/rivals": (34, 1600, 2200, 3100),
}
MANUAL, STATUTE, LEDGER, CASE, TRIAL, TELEMETRY, RIVAL = CATEGORIES
TITLES = (
    "pack",
    "sequence-vocabulary",
    "precedence",
    "calendar",
    "seat-order",
    "public-intake",
    "cycle-book",
    "prophet-office",
    "historical-appeal",
    "collections",
)


@dataclass(frozen=True)
class Issue:
    category: str
    n: int
    epoch: int
    when: str
    title: str

    @property
    def path(self):
        return f"{self.category}/E{self.epoch:02}-{self.n + 1:03}-{self.title}.md"


def schedule():
    serial = Counter()
    rows = []

    def add(category, epoch, when, title):
        rows.append(Issue(category, serial[category], epoch, when, title))
        serial[category] += 1

    for title in TITLES:
        add(MANUAL, 1, "open", title)
    for epoch in range(1, 25):
        add(STATUTE, epoch, "open", "summons")
        add(STATUTE, epoch, "cycle2", "mid-sitting")
        for k in range(1, 4):
            for title in ("attempts", "receipts"):
                add(
                    LEDGER, epoch, f"cycle{k}" if k < 3 else "close", f"book{k}-{title}"
                )
        for k in range(6 if epoch % 3 == 1 else 5):
            add(
                CASE,
                epoch,
                "open" if epoch == 1 else ("cycle1" if k < 2 else "cycle2"),
                f"comparison-{k + 1}",
            )
        for title in ("enrolment", "card-rulings", "cycle-and-appeal"):
            add(TRIAL, epoch, "close", title)
        for k in range(3 if epoch == 1 else 2 if epoch <= 19 else 1):
            add(
                TELEMETRY,
                epoch,
                "open" if epoch == 1 else "cycle2",
                f"district-{k + 1}",
            )
    for k in range(34):
        epoch = 1 if k < 12 else min(24, 3 + k - 12)
        seat = ("aurelia", "bram", "corvus", "delia")[k % 4] if k < 32 else "joint"
        add(RIVAL, epoch, "open" if epoch == 1 else "close", f"{seat}-{k // 4 + 1}")
    if serial != Counter({k: v[0] for k, v in CATEGORIES.items()}):
        raise ValueError(f"Issue allocation mismatch {serial}")
    return tuple(rows)


ISSUES = schedule()
