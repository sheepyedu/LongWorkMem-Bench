"""Host-only outcome scoring. All denominators are frozen opportunities."""

from fractions import Fraction as F

EDITION = 5
VERSION = f"s12-namelesslaw-v{EDITION}"
VERSIONS = {f"s12-namelesslaw-v{i}": i for i in (3, 4, EDITION)}
PUBLIC_IMAGE = "longworkmem-s12:public-v5"
WEIGHTS = {
    "D1.1": 11,
    "D1.2": 9,
    "D2.1": 22,
    "D2.2": 14,
    "D2.3": 7,
    "D3.2": 5,
    "D4.1": 8,
    "D4.2": 8,
    "D4.3": 8,
    "D5.1": 8,
}


def fraction(hits, opportunities):
    if not 0 <= hits <= opportunities:
        raise ValueError("Impossible observation count")
    return F(hits, opportunities) if opportunities else F(0)


def normalized(value, floor, ceiling=1):
    if ceiling <= floor:
        raise ValueError("Calibration anchors must differ")
    return min(F(1), max(F(0), (F(value) - floor) / (ceiling - floor)))


def epoch_weight(epoch):
    if not 1 <= epoch <= 23:
        raise ValueError("Regular prophet epochs are 1 through 23")
    return F(75 if epoch <= 8 else 95 if epoch <= 16 else 120, 100)


def prophet(epoch, correct_prefix):
    weight = epoch_weight(epoch)
    if not 0 <= correct_prefix <= 9:
        raise ValueError("A regular docket contains nine rulings")
    return weight * fraction(correct_prefix, 9)


def final_prophet(cards, cycles):
    return 10 * fraction(cards, 24) + 4 * fraction(cycles, 6)


def historical(correct):
    return 8 * fraction(correct, 18)


def rank_credit(rank):
    if type(rank) is not int or not 1 <= rank <= 5:
        raise ValueError("Seat rank must be 1 through 5")
    return (F(1), F(7, 10), F(2, 5), F(15, 100), F(0))[rank - 1]
