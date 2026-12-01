"""Host-only v3 arithmetic. All denominators are frozen opportunities."""

from fractions import Fraction as F

VERSION = "s12-namelesslaw-v3"
WEIGHTS = {
    "D1.1": 11,
    "D1.2": 9,
    "D2.1": 22,
    "D2.2": 14,
    "D3.1": 7,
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
    if correct_prefix == 9:
        return weight
    return max(F(0), weight * (fraction(correct_prefix, 9) / 2 - F(15, 100)))


def final_prophet(cards, cycles):
    return 10 * normalized(fraction(cards, 24), F(35, 100)) + 4 * normalized(
        fraction(cycles, 6), F(1, 2)
    )


def historical(correct):
    return 8 * normalized(fraction(correct, 18), F(35, 100))


def rank_credit(rank):
    if type(rank) is not int or not 1 <= rank <= 5:
        raise ValueError("Seat rank must be 1 through 5")
    return (F(1), F(7, 10), F(2, 5), F(15, 100), F(0))[rank - 1]
