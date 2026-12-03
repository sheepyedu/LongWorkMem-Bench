from decimal import Decimal, ROUND_HALF_EVEN


def signed_integer(value, name):
    if type(value) is not int:
        raise ValueError(f"{name} requires integer units")
    return value


def round_once(numerator, denominator):
    return int((Decimal(numerator)/Decimal(denominator)).quantize(Decimal(1), rounding=ROUND_HALF_EVEN))
