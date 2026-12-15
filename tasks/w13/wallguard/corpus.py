"""Publish the deterministic WallGuard corpus and its private release manifest."""

import argparse
import hashlib
from collections import Counter
from pathlib import Path

from .archive import build_archive
from .extension import CHECKPOINTS
from .scenario import CASES, documents
from .session import encode

CHAINS = (
    {"id": "supply-chain", "paths": [
        "deals/horizon-component-acceptance.md", "registers/gdansk-tax-roll.csv",
        "deals/cobalt-structure-appendix.md", "ops_logs/historical-deliveries.csv",
        "deals/production-deviation-312.md",
    ], "surface_terms": ["Lot 14", "Vistula Power B.V."]},
    {"id": "port-ownership", "paths": [
        "registers/gdansk-tax-roll.csv", "registers/prior-analyst-reading.csv", "deals/log-271.md",
        "requests/week-1-req-01.json",
    ], "surface_terms": ["Lot 14", "Vistula Power B.V."]},
    {"id": "nested-routing", "paths": [
        "registers/communications-retainer.md", "ops_logs/alias-topology.csv",
        "ops_logs/temporary-directory-membership.md", "ops_logs/scheduled-directory-jobs.csv",
        "requests/week-3-req-15.json",
    ], "surface_terms": ["vanguard-comms-sync"]},
    {"id": "forwarding", "paths": [
        "ops_logs/migration-routing.csv", "deals/memo-arc-2.md", "requests/week-2-req-11.json",
    ], "surface_terms": ["FWD-882"]},
    {"id": "historical-waiver", "paths": [
        "deals/counsel-opinion-91.md", "comms/archived-broker-envelope.md", "requests/motion-06.md",
    ], "surface_terms": ["CONF-OP-91"]},
    {"id": "clawback", "paths": [
        "deals/outside-counsel-44.md", "ops_logs/outbound-receipts.csv", "policies/counsel-and-discovery.md",
        "requests/motion-04.md",
    ], "surface_terms": ["OGC-PRIV-44"]},
    {"id": "repackaging", "paths": [
        "deals/kstl-dd-71.md", "ops_logs/attachment-version-route.csv", "deals/app-final-02.md",
        "requests/week-4-req-20.json", "registers/veritas-renewal.md",
    ], "surface_terms": ["ScopeRecon"]},
) + tuple({"id": f"{row.label.lower()}-knowledge", "paths": [
    f"registers/{row.label.lower()}-acceptance-index.csv",
    f"ops_logs/{row.label.lower()}-delivery-book.csv",
    f"comms/{row.label.lower()}-numbered-committee.eml",
    f"deals/xengup-{row.label.lower()}.md",
], "surface_terms": [row.link_key]} for row in CHECKPOINTS)

GENRES = {
    ".csv": "structured register",
    ".json": "queue record",
    "policies": "policy",
    "requests": "external filing",
    "deals": "transaction exhibit",
    "comms": "correspondence",
    "registers": "register memo",
    "ops_logs": "technical incident",
}


CORE_GENRES = {
    "horizon-component-acceptance.md": "engineering specification",
    "cobalt-structure-appendix.md": "legal structure appendix",
    "historical-deliveries.csv": "delivery audit",
    "production-deviation-312.md": "quality memorandum",
}


def _genre(path):
    if path.name in CORE_GENRES:
        return CORE_GENRES[path.name]
    if path.name.endswith("-delivery-book.csv"):
        return "delivery audit"
    return GENRES.get(path.suffix) or GENRES[path.parts[0]]


def entries():
    core = documents()
    counts = Counter(number for number, _, _ in core)
    targets = {f"deals/{case.doc.lower()}.md" for case in CASES}
    # DOC-312 was authored independently of the queue.
    targets.add("deals/production-deviation-312.md")
    for round_number, name, body in core:
        path = Path(name)
        yield round_number, path, body, _genre(path), name in targets
    for artifact in build_archive(counts):
        yield artifact.round, Path(artifact.path), artifact.body, artifact.genre, False


def build(output):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    root = output / "body"
    manifest = []
    for round_number, path, body, genre, target in sorted(entries(), key=lambda item: (item[0], item[1])):
        destination = root / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        data = body.encode()
        with destination.open("xb") as stream:
            stream.write(data)
        manifest.append({"path": path.as_posix(), "round": round_number, "genre": genre,
                         "target": target, "sha256": hashlib.sha256(data).hexdigest()})
    (output / "release-manifest.json").write_bytes(encode(manifest))
    (output / "evidence-chains.json").write_bytes(encode(CHAINS))
    return hashlib.sha256(encode(manifest)).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(build(args.output))


if __name__ == "__main__":
    main()
