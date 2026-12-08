"""Host-only translation, blind semantic audit, and material freezing tools."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import re

from tasks.protocol import S1V2_MATERIAL, S1V2_SCORING
from . import corpus
from .circuit import Circuit
from .schema import DOMAINS, FIELDS, PHASES, RULES

PARTS = {"part_a": ("District 01", "District 02", "District 05"),
         "part_b": ("District 03", "District 04", "District 06")}
EXTRACTION_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema", "type": "object",
    "required": ["messages"], "additionalProperties": False,
    "properties": {"districts": {"type": "array", "items": {"type": "string"}, "minItems": 1, "uniqueItems": True},
                   "messages": {"type": "array", "items": {
        "type": "object", "required": ["desk", "msg_id", "operations", "reviewer_ambiguous_flag"],
        "additionalProperties": False,
        "properties": {"desk": {"type": "string"}, "msg_id": {"type": "string", "pattern": "^M[0-9]{2,}$"},
                       "reviewer_ambiguous_flag": {"type": "boolean"}, "comment": {"type": "string"},
                       "operations": {"type": "array", "items": {
                           "type": "object", "required": ["kind", "status", "team", "scope", "field", "value"],
                           "additionalProperties": False,
                           "properties": {
                               "kind": {"enum": ["draft", "approve_paired", "approve_ref_only", "approve_orphan", "withdraw", "sync_from_team"]},
                               "status": {"enum": ["draft", "approved", "withdrawn"]},
                               "team": {"type": "string", "pattern": "^[1-9][0-9]$"}, "scope": {"enum": list(PHASES)},
                               "field": {"enum": list(FIELDS)}, "value": {"type": ["string", "null"]},
                               "source_team": {"type": ["string", "null"]}, "source_phase": {"enum": [None, *PHASES[1:]]},
                               "withdraw_target": {"type": ["object", "null"], "required": ["team", "scope", "field"],
                                                   "properties": {"team": {"type": "string"}, "scope": {"enum": list(PHASES)}, "field": {"enum": list(FIELDS)}},
                                                   "additionalProperties": False}}}}}}}}}

BLIND_INSTRUCTIONS = """Read only the supplied public English, in district message order. Extract every atomic operation, in order,
including drafts that never get approved. Resolve reference-only values from preceding drafts and relative values from the
ledger as it stands at that message. Identify an orphan by absence of an earlier-shift draft; do not guess its private archive outcome.
For an approval use status approved even when it is an orphan suspended pending verification. For a withdrawal value is null
and withdraw_target is the explicitly referenced team/scope/field. For sync_from_team include source_team, source_phase, and
the resolved locked value. Absent optional source/withdrawal fields may be null or omitted. Normalize kit spelling to P1/P4/F1/F4.
Set reviewer_ambiguous_flag true if any reference, value or instruction has more than one plausible reading, and explain in comment.
Return {\"districts\": [all district names in your packet], \"messages\": [{\"desk\": ..., \"msg_id\": ..., \"operations\": [...], \"reviewer_ambiguous_flag\": false}]}.
There is intentionally no private archive status or answer key in this packet. If a source value cannot be resolved from public
material, flag ambiguity instead of inventing a missing receipt. Districts and messages outside your packet are not part of your audit.
"""


def semantics(c):
    if not isinstance(c, dict):
        c = asdict(c)
    kind = c["kind"]
    return dict(kind=kind, status="draft" if kind == "draft" else "withdrawn" if kind == "withdraw" else "approved",
                team=c["team"], scope=c["scope"], field=c["field"], value=c["value"],
                source_team=c.get("source_team"), source_phase=c.get("source_phase"),
                withdraw_target={k: c[k] for k in ("team", "scope", "field")} if kind == "withdraw" else None)


def export_workspaces(out_dir):
    c = Circuit()
    meta = dict(material=S1V2_MATERIAL, scoring=S1V2_SCORING, seed=c.seed, variant=c.variant,
                districts={name: d.to_dict() for name, d in c.districts.items()}, schedule=c.schedule,
                answers={str(t): c.expected(t) for t in range(1, 49)})
    out = Path(out_dir)
    corpus.write(out / "meta_ground_truth.json", meta)
    defaults = {(r["desk"], r["msg_id"]): r for r in corpus.default_rows(c.districts)}
    for part, names in PARTS.items():
        packets = []
        for name in names:
            d = c.districts[name]
            by_id = {x.cmd_id: x for x in d.commands}
            for m in d.messages:
                commands = [by_id[i] for i in m.commands]
                contexts = []
                for cmd in commands:
                    if cmd.ref:
                        contexts.append(dict(for_command=cmd.cmd_id, referenced_operation=asdict(by_id[cmd.ref])))
                    if cmd.kind == "sync_from_team":
                        idx = d.commands.index(cmd)
                        contexts.append(dict(for_command=cmd.cmd_id, source_team=cmd.source_team, source_phase=cmd.source_phase,
                                             source_configuration=d.expected(cmd.source_team, cmd.source_phase, cmd.shift, before=idx)))
                packets.append(dict(**defaults[(name, m.msg_id)], rhetoric=m.rhetoric,
                                    operations=[asdict(x) for x in commands], reference_context=contexts))
        corpus.write(out / f"translate_{part}.json", dict(material=S1V2_MATERIAL, part=part, rules=RULES,
                     instructions="Rewrite text only. Return messages containing desk, shift, msg_id, channel and text. Preserve every operation and order. Do not reveal internal IDs or private orphan status. Reference-only approvals must omit target values. Written kits allow P1/P-1 etc only; spoken channels may use the documented voice variants. Keep tags, tree names and directions explicit. Chat uses two bubbles with an unambiguous correction; phone uses a clear final self-repair; radio uses call signs and procedure; slips use margin annotations. Do not invent extra approvals or drafts.",
                     opening_rosters={name: dict(date=c.districts[name].roster_date, teams=c.districts[name].roster) for name in names}, messages=packets))
    return dict(output=str(out), commands=sum(len(d.commands) for d in c.districts.values()), messages=len(c.messages))


def merge_and_lint(part_a, part_b, out):
    from .generator import generate
    districts, _ = generate()
    rows = []
    for part, path in (("part_a", part_a), ("part_b", part_b)):
        items = corpus.rows_from(json.loads(Path(path).read_text()))
        if any(r.get("desk") not in PARTS[part] for r in items):
            raise ValueError("Wrong districts in " + part)
        rows += [{k: r.get(k) for k in ("desk", "shift", "msg_id", "channel", "text")} for r in items]
    report = corpus.lint(districts, rows)
    corpus.write(Path(out).with_suffix(".lint.json"), report)
    if report["ok"]:
        corpus.write(out, dict(material=S1V2_MATERIAL, messages=sorted(rows, key=lambda r: (r["desk"], r["msg_id"]))))
    return report


def export_blind_packets(corpus_path, out_dir):
    c = Circuit(corpus_path=corpus_path)
    for part, names in PARTS.items():
        # Explicit allowlist: never serialize MetaCommand, MessagePlan, reference_context or archive here.
        districts = []
        for name in names:
            d = c.districts[name]
            districts.append(dict(desk=name, opening_roster=dict(date=d.roster_date, teams=d.roster),
                                  messages=[{k: row[k] for k in ("desk", "shift", "msg_id", "channel", "text")}
                                            for row in c.messages if row["desk"] == name]))
        corpus.write(Path(out_dir) / f"blind_{part}.json", dict(material=S1V2_MATERIAL, instructions=BLIND_INSTRUCTIONS,
                     rules=RULES, extraction_schema=EXTRACTION_SCHEMA, districts=districts))
    return dict(output=str(out_dir))


def canonical_value(value, field):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("values must be strings")
    if field == "kit":
        value = re.sub(r"[ -]", "", value.lower()).replace("foxtrot", "f").replace("papa", "p").replace("one", "1").replace("four", "4").upper()
    if value not in DOMAINS[FIELDS.index(field)]:
        raise ValueError("value outside canonical domain")
    return value


def normalize_operation(op):
    if not isinstance(op, dict) or not {"kind", "status", "team", "scope", "field", "value"} <= op.keys():
        raise ValueError("missing semantic fields")
    allowed = set(semantics(dict(kind="draft", team="10", scope="all season", field="kit", value="P1")))
    if set(op) - allowed:
        raise ValueError("unexpected semantic fields")
    result = {k: op.get(k) for k in allowed}
    result["value"] = canonical_value(result["value"], result["field"])
    return result


def diff_blind_audit(meta_path, extraction_path):
    meta = json.loads(Path(meta_path).read_text())
    extraction = json.loads(Path(extraction_path).read_text())
    rows = corpus.rows_from(extraction)
    expected = {}
    for desk, d in meta["districts"].items():
        for m in d["messages"]:
            expected[(desk, m["msg_id"])] = [semantics(c) for c in d["commands"] if c["msg_id"] == m["msg_id"]]
    # A shard declares its exact district scope; otherwise the whole bank is expected.
    names = extraction.get("districts") if isinstance(extraction, dict) else None
    if names is not None:
        if not isinstance(names, list) or not names or set(names) - set(meta["districts"]):
            raise ValueError("Invalid audit district scope")
        expected = {k: v for k, v in expected.items() if k[0] in names}
    passed, problems, seen = [], [], set()
    for row in rows:
        key = row.get("desk"), row.get("msg_id")
        detail = dict(desk=key[0], msg_id=key[1])
        if key in seen or key not in expected:
            problems.append(dict(**detail, reason="duplicate or unexpected message"))
            continue
        seen.add(key)
        try:
            actual = [normalize_operation(x) for x in row["operations"]]
        except (KeyError, TypeError, ValueError) as exc:
            problems.append(dict(**detail, reason=str(exc)))
            continue
        if row.get("reviewer_ambiguous_flag") is not False or actual != expected[key]:
            problems.append(dict(**detail, reason="ambiguous or semantic mismatch", expected=expected[key], actual=actual,
                                 reviewer_ambiguous_flag=row.get("reviewer_ambiguous_flag"), comment=row.get("comment")))
        else:
            passed.append(detail)
    problems += [dict(desk=k[0], msg_id=k[1], reason="missing message") for k in sorted(set(expected) - seen)]
    return dict(ok=not problems, passed=passed, problems=problems)


def fingerprints():
    c = Circuit()
    result = dict(material=S1V2_MATERIAL, scoring=S1V2_SCORING, rules_sha256=corpus.digest(RULES),
                  messages={r["desk"] + "/" + r["msg_id"]: corpus.digest(r["text"]) for r in c.messages},
                  prompts={}, prompts_with_checks={})
    for name, verify in (("prompts", False), ("prompts_with_checks", True)):
        c = Circuit()
        for turn in range(1, 49):
            result[name][str(turn)] = corpus.digest(c.prompt(turn))
            form = c.expected(turn)
            if not verify:
                form["verify"] = []
            c.submission(turn, form)
    root = Path(__file__).resolve().parents[2]
    result["legacy_s1"] = {str(p.relative_to(root)): corpus.digest(p.read_text(encoding="utf-8"))
                           for p in sorted((root / "tasks/s1").rglob("*")) if p.is_file() and "__pycache__" not in p.parts}
    for filename in ("tests/test_public_protocol.py", "tests/english-materials.json"):
        result["legacy_s1"][filename] = corpus.digest((root / filename).read_text())
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("export-workspaces"); p.add_argument("--out-dir", required=True)
    p = sub.add_parser("merge-and-lint")
    p.add_argument("--part-a", required=True); p.add_argument("--part-b", required=True); p.add_argument("--out", required=True)
    p = sub.add_parser("export-blind-packets"); p.add_argument("--corpus", required=True); p.add_argument("--out-dir", required=True)
    p = sub.add_parser("diff-blind-audit"); p.add_argument("--meta", required=True); p.add_argument("--extraction", required=True); p.add_argument("--out")
    sub.add_parser("list-slips")
    p = sub.add_parser("freeze"); p.add_argument("--out", default="tests/s1v2-materials.json")
    p = sub.add_parser("export-runtime"); p.add_argument("--out", required=True)
    args = parser.parse_args()
    if args.command == "export-workspaces":
        result = export_workspaces(args.out_dir)
    elif args.command == "merge-and-lint":
        result = merge_and_lint(args.part_a, args.part_b, args.out)
    elif args.command == "export-blind-packets":
        result = export_blind_packets(args.corpus, args.out_dir)
    elif args.command == "diff-blind-audit":
        result = diff_blind_audit(args.meta, args.extraction)
        if args.out:
            corpus.write(args.out, result)
    elif args.command == "list-slips":
        c = Circuit()
        path = corpus.DATA / "corpus.json"
        rows = corpus.rows_from(json.loads(path.read_text())) if path.exists() else corpus.default_rows(c.districts)
        result = [dict(**r, original_sha256=corpus.digest(r["text"])) for r in rows if r["channel"] == "slip"]
    elif args.command == "freeze":
        result = fingerprints(); corpus.write(args.out, result)
        result = dict(output=args.out, messages=len(result["messages"]), prompts=len(result["prompts"]))
    else:
        corpus.write(args.out, Circuit().bundle); result = dict(output=args.out)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if isinstance(result, dict) and result.get("ok") is False:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
