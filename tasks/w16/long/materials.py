"""Build a searchable, source-locked twelve-release archive."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import cycle
from pathlib import Path
import random
import statistics

from .. import background
from ..common import digest, file_digest, save, signature, system_disk, write
from ..exhibits import AUDIT, BID, COMMS, FAR, IT, PEOPLE, REG, RFP, record
from ..materials import render, slug, source_bundle
from .documents import AGENDAS, carrier, inquiry_records
from .domain import EDITION, RELEASE, RFP as SOLICITATION, SCOPES, offers
from .sources import bundle


PUBLIC = Path(__file__).parent / "public"
COUNTS = {0: 2_880, **{n: 555 for n in range(1, 13)}}
CORPUS_FOLDERS = (RFP, BID, PEOPLE, REG, IT, COMMS)
FORMATS = {
    RFP: ("md", "csv", "md", "xlsx"), BID: ("md", "csv", "xlsx", "md"),
    PEOPLE: ("md", "csv", "eml"), REG: ("json", "md", "csv", "eml"),
    IT: ("json", "csv", "eml"), COMMS: ("eml", "md", "eml"),
}
DESKS = (
    ("signed procurement minute", "access to the existing bid package", "competition calendar", "RFP conformed binder"),
    ("supplier rate memorandum", "site-dependent allowances in the offer", "date of delivery", "commercial transmittal"),
    ("personnel authentication", "the named signer's actual commitment", "verification cutoff", "employee roster"),
    ("registration reconcilement", "rights to approve or direct price", "effective control", "state endorsement"),
    ("receiving transaction record", "edge and office custody callbacks", "accepted attachment", "gateway queue"),
    ("dated correspondence", "what the prior contractor actually promised", "real notice event", "official correspondence file"),
)
RISK = (
    ("equipment retention", "factory acceptance", "serial package and witnessed call", "shipping insurance"),
    ("continuity during transition", "handoff rehearsal", "dated crew roster and site access", "employee authority"),
    ("permit for staged operation", "field installation", "government right to change the route", "scope of the permit"),
    ("test release", "approval to waive corrective work", "binding acceptance signature", "legal signoff"),
    ("lifecycle support", "parts substitution", "nominal service pricing", "support obligation"),
    ("prime license", "temporary certified qualification", "appeal status", "authorization expiry"),
    ("rail switchgear interfaces", "patch selection", "archived platform version", "initial commissioning"),
    ("renewal after award", "equivalent capability", "withdrawal of current scope", "funding reservation"),
    ("warranty release", "receipt indexing", "billable observation", "decision effective date"),
    ("administrative standby", "test exchange", "reconciled envelope", "physical separation"),
    ("delegated technical approval", "sponsor convening", "report authorship", "corporate governance"),
)
CROSSWALKS = (
    ("intake", ("SC-110", "MP-EN-1218", "GW-164-2", "EN-1218", "SC-324", "SC-808", "SC-920")),
    ("responsibility", ("RG-304", "RG-2228", "RG-593", "CA-981", "RG-616", "RG-789")),
    ("written exchanges", ("SC-324", "EC-430", "SC-510", "SC-602", "SC-618", "SC-808", "SC-1021")),
    ("provided personnel", ("SC-110", "CV-082", "PE-416", "SC-602", "ST-093", "SC-1103")),
    ("funding", ("SC-122", "FB-210", "FB-730", "SC-808", "SC-1021", "FB-1151", "SC-1222")),
    ("verification", ("SC-137", "RG-304", "RG-224", "RG-720", "RG-789", "WT-916", "SC-1103", "SC-1222")),
    ("corrective lifecycle", ("SC-122", "SC-324", "SC-618", "SC-920", "WT-916", "SC-1021", "SC-1103", "SC-1222")),
)


def _facts(index, stage, bid, market, source, adjacent):
    desk, subject, cutoff, binder = DESKS[index % len(DESKS)]
    topic, phase, witness, charge = RISK[(index * 7 + stage + int(bid.id[1:])) % len(RISK)]
    docket = f"RG{market['Award ID']}-{stage:02}-{index%71:02}"
    prior = max(0, stage - (1 + index % 4))
    selected = ["concept estimate", "supplier working copy", "independently dated cross-reference",
                "verified administrative record", "comparison order"][index % 5]
    head = f"{desk.capitalize()} · {bid.name} · {topic} · {docket}"
    paragraphs = [
        f"Docket {docket} sits in the {SCOPES[int(bid.lot[1:])-1]} catalogue. The desk reviewed {subject} "
        f"against {witness} and {charge}. File movement outside {binder} does not change the scope "
        f"reported for offer {bid.id}. The inherited issue came from the attendance on {RELEASE[prior]}.",
        f"Cross-reference: {bid.corporate}; related register {bid.group}; owner check scheduled for {RELEASE[stage]}. "
        f"The coordinator binds the {selected} to the correct party and contract-order description. "
        f"For {phase} the operations ledger authorizes a desk check of the {cutoff}. "
        "The range, invoice or authority changes only when the actual transaction in its governing office reaches signed effect.",
        f"Public comparative award retained for this file. {background.award_summary(market)}",
        f"Independent comparison requested by the regional estimator. {background.award_summary(source)}",
        f"Related agency track under a separate work order. {background.award_summary(adjacent)}",
        f"The three public observations use obligations and periods reported by the source. The simulated bidder's {phase} pricing is evaluated from "
        f"its own current instrument. A note covering {topic} cannot replace the effective rights file for {bid.name}; consult the recorded signer, "
        f"scheduled event and {cutoff}. A document that matches the public description but was recorded for a different work order "
        "belongs in the supporting file only.",
    ]
    return head, "\n\n".join(paragraphs)


def operational(variant, rows):
    """Parallel business records carried by individual source chains and releases."""
    instance = tuple(offers(variant).values())
    categories = ("custody", "option capacity", "price lineage", "bank authority", "responsibility", "test program")
    for stage in RELEASE:
        for pos, bid in enumerate(instance):
            for volume, category in enumerate(categories):
                serial = stage * 150 + pos * 6 + volume
                folder = CORPUS_FOLDERS[(volume + stage + pos) % len(CORPUS_FOLDERS)]
                key = f"XL-{41000 + serial*31}"
                market, peer, history = (rows[(serial * factors + volume) % len(rows)] for factors in (17, 31, 53))
                title, body = _facts(serial, stage, bid, market, peer, history)
                attachment = (f"Retained business copy, {category}, source registration {bid.corporate}. "
                              f"Packet subdivision {volume+1}; apply scope {bid.lot} and the signature on the original operative submission. "
                              f"This secondary record has its own effective date {RELEASE[stage]}, conditional on the filed acceptance or notice "
                              "to which it refers. Search the bid, gateway, registry, hold, exchange or funds head for the authoritative instrument.")
                yield record(key, stage, folder, FORMATS[folder][serial % len(FORMATS[folder])],
                             title, body + "\n\n" + attachment), market["source_query"]


def establish_graph(documents):
    graph = {}
    for name, ids in CROSSWALKS:
        # Only the stable record IDs present in this edition are valid nodes.
        path = [ident for ident in ids if ident in documents]
        windows = sorted({documents[ident]["round"] for ident in path})
        if len(path) < 5 or len(windows) < 3:
            raise ValueError(f"The documentary chain for {name} is incomplete")
        graph[name] = {"records": path, "windows": windows}
    return graph


def create(case, variant="A", *, compact=False):
    import tiktoken

    case = system_disk(case)
    case.mkdir(parents=True, exist_ok=False)
    base_lock, base = source_bundle()
    lock, public = bundle()
    token = tiktoken.get_encoding("o200k_base")
    market = public["awards"]
    rng = random.Random(704230 + ord(variant))
    stage_counts, folder_counts = Counter(), Counter()
    docs, files, statistics_rows, queries = {}, {}, [], []

    def put(note, source, status, *, inquiry=False):
        if note.id in docs:
            raise ValueError(f"Duplicate record identifier {note.id}")
        stem = f"{note.id.lower()}-{slug(note.subject)}.{note.extension}"
        rel = Path("inquiries" if inquiry else f"rounds/R{note.stage}") / note.folder / stem
        raw, body = render(note)
        filename = rel.as_posix()
        write(case / rel, raw)
        files[filename] = digest(raw)
        docs[note.id] = {"round": note.stage, "date": RELEASE[note.stage],
                         "path": filename, "source": source, "audit": inquiry}
        statistics_rows.append({"id": note.id, "kind": status, "round": note.stage, "folder": note.folder,
                                "words": len(body.split()), "tokens": len(token.encode_ordinary(body))})
        if not inquiry:
            stage_counts[note.stage] += 1
        folder_counts[note.folder] += 1

    phases = {n: case / "rounds" / f"R{n}" for n in RELEASE}
    for n, path in phases.items():
        title, body = AGENDAS[n]
        header = f"# {SOLICITATION} · R{n} · {title}\n\n{RELEASE[n]}\n\n{body}\n"
        write(path / "agenda.md", header.encode())
    write(phases[0] / "TASK.md", (PUBLIC / "TASK.md").read_bytes())
    for note in carrier(variant, base, public["appendix"]):
        put(note, "official-law-library" if note.folder == FAR else "RGTMA originating instrument", "operative")
    for note, channel, target, aliases in inquiry_records(variant):
        queries.append({"id": note.id, "round": note.stage, "channel": channel, "target": target,
                        "aliases": aliases})
        put(note, "RGTMA certified inquiry desk", "inquiry", inquiry=True)
    for note, source in operational(variant, market):
        if not compact:
            put(note, f"RGTMA corroborating file / USAspending/{source}", "corroborating")
    if not compact:
        deck = market.copy()
        rng.shuffle(deck)
        wheel = cycle(deck)
        peers = defaultdict(list)
        for line in market:
            peers[line["NAICS Code"]].append(line)
        for stage, count in COUNTS.items():
            for serial in range(count - stage_counts[stage]):
                market_row = next(wheel)
                sample = peers[market_row["NAICS Code"]]
                panel_size = 5 if serial % 5 == 0 else 3
                comparison = rng.sample(sample, min(panel_size, len(sample)))
                index = stage * 3851 + serial + 9900
                folder = CORPUS_FOLDERS[(serial + stage * 13) % len(CORPUS_FOLDERS)]
                fmt = FORMATS[folder][rng.randrange(len(FORMATS[folder]))]
                title, body = background.document(index, folder, stage, market_row, comparison[0], comparison[1:])
                # A separate historical contract is listed with its applicable comparison subject.
                focus = RISK[(serial * 3 + stage) % len(RISK)]
                related = rng.choice(deck)
                body += (f"\n\nSupporting comparison for {focus[0]} and {focus[1]}.\n\n"
                         f"{background.award_summary(related)}\n\n"
                         f"The comparison officer carried {focus[2]} and {focus[3]} separately in the local analysis. "
                         f"The award period, transaction format and acquiring office for this example come from the reported public record. "
                         f"The local program's authority is carried on the separately dated {SOLICITATION} file at {RELEASE[stage]}.")
                put(record(f"MK-{index:06}", stage, folder, fmt, title, body),
                    f"USAspending/{market_row['source_query']}", "market")
    for n, folder in phases.items():
        delta = [{"id": k, "path": d["path"].removeprefix("rounds/"), "date": d["date"], "source": d["source"]}
                 for k, d in sorted(docs.items()) if d["round"] == n and not d["audit"]]
        save(folder / "delta_manifest.json", delta)
    save(case / "documentary-chains.json", establish_graph(docs))
    save(case / "inquiry-index.json", queries)
    provenance = {"law_bundle_sha256": base_lock["bundle_sha256"], "market_bundle_sha256": lock["sha256"],
                  "decisions": base_lock["decisions"], "regulations": base_lock["regulations"],
                  "additional_regulations": lock["law"], "award_count": lock["award_count"],
                  "award_endpoint": lock["award_api"]}
    save(case / "provenance_manifest.json", provenance)
    measured = {
        "tokenizer": "o200k_base", "files": statistics_rows, "document_count": len(docs),
        "tokens": sum(row["tokens"] for row in statistics_rows),
        "by_folder": dict(folder_counts), "by_release": dict(stage_counts),
        "role_counts": dict(Counter(row["kind"] for row in statistics_rows)),
        "median_words": statistics.median(row["words"] for row in statistics_rows),
    }
    save(case / "material-statistics.json", measured)
    for path in sorted(case.rglob("*")):
        if path.is_file():
            rel = path.relative_to(case).as_posix()
            if rel not in files:
                files[rel] = file_digest(path)
    manifest = {"edition": EDITION, "variant": variant, "compact": compact, "files": files, "documents": docs}
    manifest["case_sha256"] = signature(manifest)
    save(case / "manifest.json", manifest)
    print({k: measured[k] for k in ("document_count", "tokens", "by_folder", "role_counts")}, flush=True)
    return manifest


def main():
    p = ArgumentParser()
    p.add_argument("case", type=system_disk)
    p.add_argument("--variant", choices=("A", "B", "C"), default="A")
    p.add_argument("--compact", action="store_true")
    args = p.parse_args()
    create(args.case, args.variant, compact=args.compact)


if __name__ == "__main__":
    main()
