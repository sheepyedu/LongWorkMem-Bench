"""Exact JSON money and unambiguous object fields for the fiscal office."""

import json
from decimal import Decimal, InvalidOperation


class AmbiguousField:
    """A repeated key contained different JSON values."""


AMBIGUOUS = AmbiguousField()


def same_json(left, right):
    if (
        isinstance(left, (int, Decimal))
        and not isinstance(left, bool)
        and isinstance(right, (int, Decimal))
        and not isinstance(right, bool)
    ):
        return left == right
    if type(left) != type(right) or left is AMBIGUOUS or right is AMBIGUOUS:
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(
            same_json(v, right[k]) for k, v in left.items()
        )
    if isinstance(left, list):
        return len(left) == len(right) and all(
            same_json(a, b) for a, b in zip(left, right)
        )
    return left == right


def unambiguous(pairs):
    fields = {}
    for name, value in pairs:
        if name in fields and not same_json(fields[name], value):
            fields[name] = AMBIGUOUS
        else:
            fields[name] = value
    return fields


def exact_decimal(token):
    try:
        return Decimal(token)
    except InvalidOperation:
        return AMBIGUOUS


def exact_integer(token):
    return int(token) if len(token) < 100 else exact_decimal(token)


def read_form(data):
    try:
        return json.loads(
            data,
            parse_int=exact_integer,
            parse_float=exact_decimal,
            object_pairs_hook=unambiguous,
            parse_constant=lambda _: AMBIGUOUS,
        )
    except RecursionError as exc:
        raise ValueError("Form nesting is too deep to process.") from exc


def check_order_tree(value):
    """Nonmonetary fields must remain ordinary JSON and cannot be ambiguous."""
    if value is AMBIGUOUS or isinstance(value, Decimal):
        raise ValueError("Conflicting fields or a non-integral numeric instruction.")
    if isinstance(value, dict):
        for item in value.values():
            check_order_tree(item)
    elif isinstance(value, list):
        for item in value:
            check_order_tree(item)
