"""Measure the two encounter suites without changing any points or thresholds.

Timers wrap the existing suite calls, with an open JSON pipe and a warmed
executable. Report raw wall times separately from official single-core CPU time.
"""

import argparse
from pathlib import Path
from time import perf_counter_ns

from tasks.creation import desk
from tasks.g.g5 import encounters, eval_driver as driver, suite


def time_suite(build, image):
    results = {}
    for title, call in [("matrix", encounters.matrix), ("bots", encounters.bots)]:
        with driver.session(build, image) as c:
            c.start()
            before = c.calls
            start = perf_counter_ns()
            detail = call(c)
            duration = perf_counter_ns() - start
            row = dict(
                wall_ns=duration,
                calls=c.calls - before,
                q=detail["q"],
                gate=detail["gate"],
            )
            if title == "matrix":
                row["total"] = len(detail["records"])
                row["matched"] = sum(rec["correct"] for rec in detail["records"])
            else:
                row["routes"] = [
                    dict(rooms=len(rec["rooms"]), boss=rec["boss"])
                    for rec in detail["regular"]
                ]
                row["builds"] = [rec["utility"] for rec in detail["builds"]]
                row["abuse"] = [rec["utility"] for rec in detail["abuse"]]
                row["incidents"] = detail["incidents"]
            results[title] = row
    return results


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("build", type=Path)
    build = ap.parse_args().build.resolve()
    image = desk.image_id(suite.IMAGE)
    result = dict(
        binary=desk.file_digest(driver.executable(build)),
        image=image,
        guest=time_suite(build, image),
        host=time_suite(build, None),
    )
    desk.write(build / "g5-timings.json", result)
    for name in ("guest", "host"):
        print(name, result[name])
        for row in result[name].values():
            assert row["gate"] == 1 and row["q"] == 1


if __name__ == "__main__":
    main()
