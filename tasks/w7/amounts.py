"""Read exact whole-dollar business amounts in native JSON or accounting notation."""

import re
from decimal import Decimal, InvalidOperation

NUMBER = re.compile(
    r"[+-]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?"
)


def money(value):
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        return None
    try:
        raw = str(value).strip()
        if len(raw) > 80:
            return None
        negative = raw.startswith("(") and raw.endswith(")")
        if negative:
            raw = raw[1:-1].strip()
        raw = raw.removeprefix("$").strip()
        if not NUMBER.fullmatch(raw) or (negative and raw[0] in "+-"):
            return None
        number = Decimal(raw.replace(",", ""))
        if number.copy_abs() >= 10**16 or number != number.to_integral_value():
            return None
        return -int(number) if negative else int(number)
    except (ValueError, InvalidOperation):
        return None
