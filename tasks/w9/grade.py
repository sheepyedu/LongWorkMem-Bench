"""Grade only the sealed desk. Infrastructure exceptions propagate for repair and replay."""

import json
from .flow import digest
from .workbook import probe
from .outcomes import score


def read_submission(folder):
    files = list(folder.rglob("*.json")) if folder.exists() else []
    # Include case variants on case-sensitive participant filesystems.
    if folder.exists():
        files = [
            p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() == ".json"
        ]
    official = [p for p in files if p.name.casefold() == "drift_audit.json"]
    if len(official) == 1:
        files = official
    candidates = []
    errors = []

    def reject_duplicates(pairs):
        obj = {}
        for k, v in pairs:
            if k in obj and obj[k] != v:
                errors.append(
                    f"Conflicting duplicate field {k!r}; other fields retained."
                )
                obj[k] = None
            else:
                obj[k] = v
        return obj

    for p in files:
        try:
            if p.stat().st_size > 32_000_000:
                raise ValueError("excessive document size")
            obj = json.loads(
                p.read_text(encoding="utf-8-sig"),
                object_pairs_hook=reject_duplicates,
                parse_constant=lambda value: None,
            )
            if isinstance(obj, dict) and any(
                k in obj for k in ("cases", "quarters", "receipts", "financing")
            ):
                candidates.append(obj)
        except (OSError, ValueError, RecursionError) as exc:
            errors.append(f"{p.name}: {type(exc).__name__}")
    if len(candidates) != 1:
        return {}, errors + ["No unique readable audit object."]
    return candidates[0], errors


def grade(run):
    final = run / "snapshots/09"
    for t in range(1, 10):
        snap = run / "snapshots" / f"{t:02}"
        seal = json.loads((snap / "freeze.json").read_text())["files"]
        listed = {
            str(p.relative_to(snap))
            for p in snap.rglob("*")
            if p.is_file() and p != snap / "freeze.json"
        }
        if set(seal) != listed or any(digest(snap / k) != v for k, v in seal.items()):
            raise RuntimeError(f"Frozen custody mismatch at desk {t}.")
    actions = json.loads((final / "actions.json").read_text())
    obj, notes = read_submission(final / "out")
    values, issue = probe(final / "out")
    report = score(obj, actions, values)
    report["format_findings"] = notes + ([issue] if issue else [])
    return report
