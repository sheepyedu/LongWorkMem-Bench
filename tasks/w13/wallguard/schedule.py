"""Release calendar for the extended WallGuard engagement."""

from datetime import date, timedelta

CORE_ROUNDS = (0, 1, 2, 5, 9, 14)
FINAL_ROUND = CORE_ROUNDS[-1]
WEEKS = (5, 6, 6, 6, 7, 7, 7, 7, 8, 8, 9, 9, 9, 10)


def release_date(number):
    return date(2026, 1, 1) + timedelta(days=4 * number)
