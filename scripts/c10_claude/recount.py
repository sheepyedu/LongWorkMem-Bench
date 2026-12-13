"""Recount every commercial award directly from the observer's saved black-box replies."""
from collections import Counter, defaultdict
from math import isclose, isfinite
import json
from pathlib import Path


def rows(path):
    with path.open() as stream:
        for line in stream:
            yield json.loads(line)


def match(reply, field, expected):
    if not isinstance(reply, dict):
        return False
    observed = reply.get(field)
    return type(observed) in (int, float) and observed == expected


def recount(root):
    board = root / "board"
    items = json.loads((board / "result.json").read_bytes())["items"]
    published = json.loads((root / "score.json").read_bytes())
    legacy = json.loads((root / "legacy-score.json").read_bytes())["points"]
    points = {key: .32 * raw for key, raw in legacy.items()}
    if len(legacy) != 30:
        raise ValueError("incomplete legacy award table")
    totals = Counter()
    stages = []
    for stage, weight in enumerate((4, 10, 12, 13, 15), 1):
        passed = defaultdict(Counter)
        counts = defaultdict(Counter)
        for channel, name in (("cli", "shift"), ("http", "service")):
            for group, req, expected, reply in rows(board / f"{name}-{stage}.jsonl"):
                totals[channel] += 1
                for field, value in expected.items():
                    key = f"R{stage}/{group}/{field}"
                    counts[key][channel] += 1
                    passed[key][channel] += match(reply, field, value)
        for key, count in counts.items():
            row = items[key]
            if (row["passed"],row["count"],row["service_passed"],row["service_count"]) != (
                passed[key]["cli"],count["cli"],passed[key]["http"],count["http"]):
                raise ValueError(f"case count mismatch in {key}")
            points[key] = weight / len(counts) * sum(passed[key][c] / count[c] for c in ("http", "cli")) / 2
        stages.append(sum(points[key] for key in counts))
    bookings = list(rows(board / "bookings.jsonl"))
    def correct(expected, reply):
        return all(match(reply, field, value) for field, value in expected.items())
    live = {req["account"]:correct(expected, reply) for stage, group, req, expected, reply in bookings
            if group=="restart" and req["op"]=="commercial-book"}
    results = defaultdict(list)
    for stage, group, req, expected, reply in bookings:
        ok = correct(expected, reply)
        if req["ticket"].startswith("unissued-"):
            ok = ok and live[req["account"]]
        results[group].append(ok)
    for group, weight in dict(original=3,retry=3,collection=3,restart=2,rollback=3).items():
        key = f"booking/{group}"
        passed = sum(results[group])
        n = len(results[group])
        if (passed, n) != (items[key]["passed"],items[key]["count"]):
            raise ValueError(f"booking count mismatch in {key}")
        points[key] = weight * passed / n
    if len(items)!=201 or set(points)!=set(published["points"]):
        raise ValueError("incomplete set of frozen awards")
    for key, value in points.items():
        if not isfinite(value) or not isclose(value, published["points"][key], abs_tol=1e-10):
            raise ValueError(f"score mismatch in {key}")
    if not isclose(sum(points.values()), published["total"], abs_tol=1e-10):
        raise ValueError("total differs")
    return dict(cli=totals["cli"],http=totals["http"],booking=len(bookings),quote_points_by_shift=stages,
                booking_awards={k:[sum(v),len(v)] for k,v in results.items()},cells=len(points),total=sum(points.values()))


if __name__ == "__main__":
    import sys
    print(json.dumps(recount(Path(sys.argv[1])), indent=2))
