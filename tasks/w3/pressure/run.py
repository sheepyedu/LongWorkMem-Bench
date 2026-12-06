"""Freeze, execute and audit the full Harbor 2.0 blind run."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from tasks.w3.casebook import SHIFTS
from tasks.w3.freeze import inputs as common_inputs, preflight_report
from tasks.w3.desk import read_jsonl
from tasks.w3.gateway import ENDPOINTS
from tasks.w3.native import IMAGE, KEY_NAMES, PARTICIPANT, Edition, coordinator, settings, system_path, write_json
from tasks.w3.preflight import Fixture as BasicFixture
from tasks.w3.sources import ROOT, digest, wire
from .book import VERSION, make
from .desk import Desk, replay
from .protocol import TOOLS
from .reference import Reference, candidate, postings
from .score import grade

SEAL_VERSION = "harbor-private-freeze-2.1"


def edition():
    handbook = PARTICIPANT.read_text() + "\n\n" + (Path(__file__).parent / "FINANCE.md").read_text()
    return Edition(make, Desk, replay, grade, TOOLS, handbook)


def inputs(book):
    return {**common_inputs(book), "bench_version": VERSION,
            "handbook_sha256": digest(edition().handbook.encode()),
            "tool_schema_sha256": digest(wire(TOOLS)),
            "fiscal_orders": sum(map(len, book.initial)), "fiscal_reviews": sum(map(len, book.reviews))}


def preflight(family, binary, catalog, output):
    fixture = BasicFixture(family)
    book = make()
    ref = Reference(book)
    original = book.initial[0][1]
    prior = ref.expected(1, original.identifier)
    prior_cash = postings(None, prior)
    prior["remittance"] = [{"ledger": k, "cents": n} for k, n in prior_cash.items()]
    amend_id = next(new.identifier for new, old in book.reviews[5] if original == old)
    revised = ref.expected(6, amend_id, True, f"TAX-{original.identifier}")
    new_cash = postings(None, revised)
    revised["remittance"] = [{"ledger": k, "cents": new_cash.get(k, 0)-prior_cash.get(k, 0)}
                            for k in sorted(set(prior_cash)|set(new_cash))
                            if new_cash.get(k, 0)!=prior_cash.get(k, 0)]
    fixture.plans[1].extend([
        ("desk_status", {"section": "calculate", "expressions": ["roundc(12345*6500/1000000)"]}),
        ("post_batch", {"kind": "tax", "batch_id": "R1-fiscal", "rows": [prior]}),
    ])
    fixture.plans[6] = [
        ("desk_status", {"section": "tax_history", "keys": [original.identifier]}),
        ("post_batch", {"kind": "tax_review", "batch_id": "R6-fiscal", "rows": [revised]}),
    ]
    result = coordinator(family, binary, catalog, output, stub=fixture, window_count=8,
                         timeout=180, edition=edition())
    rows = [r for r in read_jsonl(output/"desk-events.jsonl") if r["event"] == "tool"]
    assert [(r["shift"], r["tool"]) for r in rows] == fixture.calls
    assert all(r["result"]["ok"] for r in rows)
    for r in rows:
        if r["tool"] == "post_batch":
            assert all(item["accepted"] for item in r["result"]["rows"])
    calc, = [r for r in rows if r.get("arguments", {}).get("section") == "calculate"]
    assert calc["result"]["results"] == [{"value": 80}]
    tax_records = [r for r in rows if r.get("arguments", {}).get("kind") in {"tax", "tax_review"}]
    assert len(tax_records) == 2
    assert tax_records[1]["result"]["rows"][0]["cash_after"] == new_cash
    proof = {**result, "passed": True, "family": family, "fixture_calls": len(rows),
             "verified_fiscal_remittance": True, "observed_effort": sorted(fixture.efforts),
             "edition_inputs_sha256": digest(wire(inputs(book)))}
    if family == "codex":
        assert fixture.efforts == {"high"}
    write_json(output/"preflight.json", proof)
    return proof


def offline(path, codex, claude, catalog, codex_proof, claude_proof):
    path = system_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() or path.with_suffix(".reference.jsonl").exists():
        raise ValueError("Choose a new freeze path.")
    run = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(ROOT/"tests"), "-v"],
                         capture_output=True, timeout=300)
    log = run.stdout + run.stderr
    path.with_suffix(".tests.log").write_bytes(log)
    print(log.decode(), end="")
    run.check_returncode()
    book = make()
    ref = Reference(book)
    journal = path.with_suffix(".reference.jsonl")
    gold, null = Desk(book, journal), Desk(book)
    for shift in range(1, SHIFTS + 1):
        gold.open(shift)
        candidate(ref, gold, shift)
        gold.cutoff()
        null.open(shift)
        null.cutoff()
    result = grade(book, replay(book, journal))
    assert result["end_to_end_finished"] and result["score"] == 100 and grade(book, null)["score"] == 0
    family_settings = {"codex": settings("codex", system_path(codex), system_path(catalog), IMAGE, None),
                       "claude": settings("claude", system_path(claude), system_path(catalog), IMAGE, None)}
    proofs = {fam: preflight_report(folder, fam, family_settings[fam])
              for fam, folder in (("codex", codex_proof), ("claude", claude_proof))}
    pinned = inputs(book)
    for proof in proofs.values():
        assert proof["report"]["verified_fiscal_remittance"]
        assert proof["report"]["edition_inputs_sha256"] == digest(wire(pinned))
    seal = {"format": SEAL_VERSION, "inputs": pinned, "families": family_settings, "proofs": proofs,
            "offline": {"tests_sha256": digest(log), "reference_sha256": digest(journal.read_bytes()),
                        "reference_score": 100, "empty_score": 0,
                        "assertions": {name: group["total"] for name, group in result["groups"].items()}}}
    write_json(path, seal)
    print(f"Sealed {VERSION}, {len(pinned['business_shifts'])} shifts, {pinned['shelf_count']} files, "
          f"{sum(seal['offline']['assertions'].values())} assertions, {digest(path.read_bytes())}")


def verify(path, family, binary, catalog):
    raw = system_path(path).read_bytes()
    seal = json.loads(raw)
    if seal["format"] != SEAL_VERSION or seal["inputs"] != inputs(make()):
        raise ValueError("The pressure freeze does not match the live evaluator and participant documents.")
    if seal["families"][family] != settings(family, system_path(binary), system_path(catalog), IMAGE, None):
        raise ValueError("The native client does not match the frozen configuration.")
    if seal["offline"]["reference_score"] != 100 or not all(x["report"]["passed"] for x in seal["proofs"].values()):
        raise ValueError("The pressure tests are incomplete.")
    return digest(raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for mode in ("preflight", "live"):
        p = commands.add_parser(mode)
        p.add_argument("family", choices=ENDPOINTS)
        p.add_argument("output", type=Path)
        p.add_argument("--binary", required=True, type=Path)
        p.add_argument("--catalog", required=True, type=Path)
        if mode == "live":
            p.add_argument("--freeze", required=True, type=Path)
            p.add_argument("--resume", action="store_true")
    freeze_parser = commands.add_parser("freeze")
    freeze_parser.add_argument("output", type=Path)
    for name in ("codex", "claude", "catalog", "codex-proof", "claude-proof"):
        freeze_parser.add_argument(f"--{name}", required=True, type=Path)
    audit = commands.add_parser("audit")
    audit.add_argument("run", type=Path)
    audit.add_argument("output", type=Path)
    a = parser.parse_args()
    if a.command == "freeze":
        offline(a.output, a.codex, a.claude, a.catalog, a.codex_proof, a.claude_proof)
    elif a.command == "preflight":
        print(wire(preflight(a.family, a.binary, a.catalog, a.output)).decode())
    elif a.command == "audit":
        from tasks.w3.audit import summarize
        result = summarize(a.run, a.output, edition=edition())
        print(wire({k: v for k, v in result.items() if k != "shifts"}).decode())
    else:
        seal = verify(a.freeze, a.family, a.binary, a.catalog)
        key = os.environ.get(KEY_NAMES[a.family])
        if not key:
            parser.error(f"Set {KEY_NAMES[a.family]} in the host credential environment.")
        print(wire(coordinator(a.family, a.binary, a.catalog, a.output, credential=key, freeze=seal,
                               resume=a.resume, edition=edition())).decode())


if __name__ == "__main__":
    main()
