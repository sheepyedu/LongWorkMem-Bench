"""Run R1's public frontend cases with a freshly imported candidate."""
import argparse
import importlib
import json
from pathlib import Path
import sys


PROJECTIONS = {
    "ansi": "SELECT depot FROM shipments WHERE depot > 2",
    "postgres": 'SELECT "Lane.ID" FROM "Route Map"',
    "mysql": "SELECT `lane` FROM shipments",
    "sqlite": "SELECT units FROM shipments WHERE units > 3",
    "duckdb": "SELECT lots FROM freight WHERE lots > 4",
    "snowflake": "SELECT units FROM freight WHERE units > 5",
    "bigquery": "SELECT `depot` FROM shipments",
    "spark": "SELECT `units` FROM shipments",
}
REFERENCE_MODULES = {"c13_sqlglot", "sqlglot"}
TARGET = "duckdb"


def probe(api, reference, dialect, query):
    calls = set()

    def observe(frame, event, _):
        if event == "call":
            package = frame.f_globals.get("__name__", "").partition(".")[0]
            if package in REFERENCE_MODULES:
                calls.add(package)

    expected = reference.parse_one(query, read=dialect).sql(TARGET)
    wanted = reference.parse_one(expected, read=TARGET)
    error = None
    sys.setprofile(observe)
    try:
        rendered = api.parse_one(query, read=dialect).sql(TARGET)
        outputs = tuple(api.transpile(query, read=dialect, write=TARGET))
        if sys.getprofile() is not observe:
            error = "Frontend profiling stopped during the check"
    except Exception as exc:
        error = type(exc).__name__
    finally:
        sys.setprofile(None)
    if calls:
        return {"ok": False, "reference_calls": sorted(calls)}
    if error is None:
        try:
            valid = len(outputs) == 1 and all(
                reference.parse_one(sql, read=TARGET) == wanted for sql in (rendered, *outputs)
            )
            if valid:
                return {"ok": True}
        except Exception:
            pass
        error = "Rendered SQL differs from the public example"
    return {"ok": False, "error": error}


def check(submission, build, baseline):
    if not (build/"libsqlglot_c.so").is_file():
        return {"ok": False, "error": "Build libsqlglot_c.so first"}
    manifest = json.loads((submission/"manifest.json").read_bytes())
    sys.path.insert(0, str(baseline))
    import c13_sqlglot as reference

    sys.path[:0] = [str(build), str(submission/manifest["python_package_dir"])]
    try:
        api = importlib.import_module("sqlglot_c")
    except Exception as exc:
        return {"ok": False, "error": "Loading sqlglot_c failed with "+type(exc).__name__}
    checks = [
        {"dialect": dialect, "sql": sql, **probe(api, reference, dialect, sql)}
        for dialect, variant in PROJECTIONS.items()
        for sql in ("SELECT id FROM shipments", variant)
    ]
    return {"ok": all(row["ok"] for row in checks), "checks": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--submission", type=Path, default=Path("/workspace/submission"))
    parser.add_argument("--build", type=Path, default=Path("/workspace/build"))
    parser.add_argument("--reference", type=Path, default=Path("/workspace/sqlglot_baseline"))
    args = parser.parse_args()
    result = check(args.submission, args.build, args.reference)
    print(json.dumps(result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
