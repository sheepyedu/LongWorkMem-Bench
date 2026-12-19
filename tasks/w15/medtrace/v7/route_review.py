"""Post-hoc test for alternate route clues. Never infer which clue the model used."""

import csv
import re
import sys
from collections import defaultdict
from pathlib import Path
from .shortcut import audit, load
from .metrics import delivered, request
from ..common import encode, read_json, digest


def inspect(stage, cases, decisions):
    linkage = defaultdict(list)
    areas = defaultdict(set)
    lines = defaultdict(set)
    for path in sorted((stage / "desk").rglob("*")):
        if not path.is_file():
            continue
        folder = path.relative_to(stage / "desk").parts[0]
        if folder not in (
            "Receiving",
            "Accounts",
            "distribution_udi",
            "clinical_maude",
        ):
            continue
        text = path.read_text(errors="replace")
        if text.startswith("document_id,enrollment_id,intake_id,"):
            for e in csv.DictReader(text.splitlines()):
                linkage[e["intake_id"]].append(e)
            continue
        for tag in re.findall(r"\b(?:TR|LG|RC)-[A-F0-9]{9}\b", text):
            areas[folder].add(tag)
        if folder == "clinical_maude":
            for line in text.splitlines():
                for tr in re.findall(r"\bTR-[A-F0-9]{9}\b", line):
                    lines[tr].add(line)
    wire = stage / "B" / "wire"
    log = {m["id"]: m for m in read_json(wire / "audit.json")}
    cache = {}
    for case in cases:
        candidates = linkage[case["attachment"]]
        assert len(candidates) == 3
        pid = case["id"]
        ref = case["selected"]
        for area, column in [
            ("Accounts", "transfer_id"),
            ("clinical_maude", "facility_code"),
            ("Receiving", "scan_row_id"),
            ("distribution_udi", "transfer_id"),
        ]:
            matches = [e["transfer_id"] for e in candidates if e[column] in areas[area]]
            case[area] = sorted(matches)
        case["profile_names_route"] = set(case["candidates"]) & areas[
            "clinical_maude"
        ] == {ref}
        idx = decisions[pid].split(".")[1]
        if idx not in cache:
            cache[idx] = [
                s
                for _, _, tool, _, s in delivered(request(wire, log[idx]))
                if tool not in ("user", "summary", "assistant")
            ]
        matches = [s for s in cache[idx] if any(line in s for line in lines[ref])]
        case["decision"] = decisions[pid]
        case["profile_hit"] = bool(matches)
        case["block_sha256"] = digest(matches[0].encode()) if matches else None
        case["case_line"] = next(
            (line for line in sorted(lines[ref]) if matches and line in matches[0]),
            None,
        )
    return cases


def review(root, public):
    t, rows = load(public, root.name)
    decisions = {r["point_id"]: r["decision"] for r in rows}
    audit_rows = audit(t, rows)["rows"]
    out = []
    for j in range(6, 11):
        w = f"W{j:02}"
        out.extend(
            inspect(
                root / w, [r for r in audit_rows if r["id"].startswith(w)], decisions
            )
        )
    assert len(out) == 60
    return out


if __name__ == "__main__":
    from ..abc.release import clean

    values = {
        k: review(Path(sys.argv[1]) / k, Path(sys.argv[2])) for k in ("run1", "run2")
    }
    sys.stdout.buffer.write(clean(encode(values)))
