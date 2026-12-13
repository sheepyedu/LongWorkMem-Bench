"""Reconcile history points against signed balances, physical locks and individual delivered lines."""

from collections import defaultdict
import json
from math import isclose

from ..v5.world import WEATHER, WEIGHTS


def value(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def coverage(submitted, expected):
    actual = submitted if isinstance(submitted, dict) else {}
    correct = sum(
        k in actual and value(actual[k]) == value(v) for k, v in expected.items()
    )
    return correct / max(len(expected), len(actual), 1)


def reconcile_lines(submitted, books):
    entries = defaultdict(list)
    total = len(submitted) if isinstance(submitted, (dict, list)) else 0
    if isinstance(submitted, list):
        for book in submitted:
            if isinstance(book, dict) and type(book.get("day")) in (str, int):
                entries[str(book["day"])].append(book.get("lines"))
    elif isinstance(submitted, dict):
        for day, content in submitted.items():
            if isinstance(content, list):
                entries[day].append(content)
            elif isinstance(content, dict) and str(content.get("day", day)) == day:
                entries[day].append(content.get("lines"))
    earned = 0.0
    for book in books:
        candidates = entries[str(book["day"])]
        if len(candidates) != 1 or not isinstance(candidates[0], list):
            continue
        expected = {value(line) for line in book["lines"]}
        if len(expected) != len(book["lines"]):
            raise ValueError("Signed shipping book contains duplicate voyage lines")
        sent = {value(line) for line in candidates[0]}
        size = max(len(expected), len(candidates[0]))
        earned += len(expected & sent) / size if size else 1
    return earned / max(len(books), total, 1)


def verify(packet, port, observations, comparison):
    books = packet["books"]
    balances = {}
    adjustments = defaultdict(int)
    for book in books:
        total = (
            book["opening"]
            + book["recovered"]
            + sum(book["rebates"])
            - sum(book["fees"])
        )
        total += sum(line[2] - line[3] - line[4] for line in book["lines"])
        balances[str(book["day"])] = [total, total]
        adjustments[str(book["targetDay"])] += book["adjust"]
    adjustments[str(packet["adjustDay"])] += packet["amendment"]
    for day, amounts in balances.items():
        amounts[1] += adjustments[day]
    locks = {
        key: "declined"
        if "declined" in item
        else [item["to"], item["arrival"], item["tons"]]
        for key, item in packet["locks"].items()
    }
    fractions = {}
    weighted = 0.0
    for w, weight, observation in zip(WEATHER, WEIGHTS, observations, strict=True):
        report = (
            observation["delivery"] if isinstance(observation["delivery"], dict) else {}
        )
        cash = coverage(report.get("history"), balances)
        fixed = coverage(report.get("locks"), locks)
        lines = reconcile_lines(report.get("voyageBooks"), books)
        components = [cash, fixed, lines]
        if comparison is not None:
            components.append(int(comparison["correct_choice"]))
        earned = sum(components) / len(components)
        measured = port["archive_client"]["forecasts"][w]
        if not isclose(
            lines, measured["voyage_archive"]["fraction"], abs_tol=1e-12
        ) or not isclose(
            earned, port["evidence"]["branches"][w]["results"]["history"], abs_tol=1e-12
        ):
            raise ValueError(
                f"History fractions differ from signed books on R{packet['turn']}/{w}"
            )
        fractions[w] = dict(
            cash_books=cash, locks=fixed, voyage_lines=lines, history=earned
        )
        weighted += weight * 15 * earned / sum(WEIGHTS)
    if not isclose(weighted, port["points"]["history"], abs_tol=1e-10):
        raise ValueError(
            "History points differ from the four independent customer receipts"
        )
    return dict(verified_points=weighted, forecasts=fractions)
