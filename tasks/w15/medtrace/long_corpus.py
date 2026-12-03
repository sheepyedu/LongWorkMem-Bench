"""Expand the frozen core with post-inspection records and distinct FDA archives."""

import argparse
from collections import Counter, deque
from dataclasses import asdict
from datetime import timedelta
from pathlib import Path
import random
import re
import shutil

from .common import CATEGORIES, CORE_ROUNDS, QUOTAS, ROOT, digest, encode, read_json, system_path, write_atomic
from .continuation import create_packets, publish_packets
from .corpus import (
    EPISODE_START, NEAR_MATCH, PREFERRED, ROUTES, SOURCE_ORDER, TOPICS, WORDS, WORKFLOW,
    doc_id, entry, format_material, load, load_materials, unlock_entries,
)

EXPANSION_COUNTS = (170, 125, 130, 125, 130, 125, 225, 225, 225, 230, 230, 210)


def archive_lengths(rng, count):
    bands = [(360, 560), (650, 1020), (1280, 1810), (2560, 4100)]
    chosen = rng.choices(bands, weights=(54, 25, 17, 4), k=count)
    return [rng.randint(start, stop) for start, stop in chosen]


def archive_expansion(output, index, already, root):
    pools, _ = load_materials(root)
    baseline_ids = {identifier for row in index["records"] for identifier in row["source_ids"]}
    for kind, catalog in pools.items():
        candidates = sorted((row for row in catalog.values() if row.id not in baseline_ids),
                            key=lambda row: digest(("long archive:" + row.id).encode()))
        seen = set()
        unique = []
        for candidate in candidates:
            normalized = re.sub(r"\b\d+\b", "#", candidate.body.casefold())
            if normalized not in seen:
                seen.add(normalized)
                unique.append(candidate)
        pools[kind] = deque(unique)

    rng = random.Random("MedTrace extra background archive 11 rounds")
    authored = Counter(row.round for row in already)
    output_entries = []
    seq = 0
    for number, count in enumerate(EXPANSION_COUNTS):
        for target in archive_lengths(rng, count - authored[number]):
            seq += 1
            area = rng.choices(CATEGORIES, weights=(1, 17, 17, 16, 14, 15, 20))[0]
            workflow = rng.choice(WORKFLOW[area])
            routing = rng.choice(ROUTES)
            day = (EPISODE_START - timedelta(days=11 + 11 * seq % 221)).isoformat()
            key = f"extended-provenance-{number}-{seq}"
            identifier = doc_id(key)
            path = f"{area}/{routing}/{day}/{workflow}-xp-{221000+seq}.md"
            sections = []
            source_ids = []
            count_words = 0
            attempts = 0
            while count_words < target - 14:
                preferred = PREFERRED[area][attempts % len(PREFERRED[area])] if attempts < 2 else "event"
                source = next((kind for kind in (preferred, "event", *SOURCE_ORDER) if pools[kind]), None)
                if source is None:
                    raise ValueError("Insufficient unused published records for the extended corpus")
                record = pools[source].popleft()
                remainder = target - count_words
                # This excerpt can point at multiple eligible MAUDE narratives in the frozen source response.
                body, size = format_material(record, remainder)
                header = f"{TOPICS[source]} · {record.id}"
                if record.aliases:
                    header += "\nRelated identifiers " + " ".join(record.aliases)
                sections.append(f"{header}\n\n{body}")
                source_ids.extend((record.id, *record.aliases))
                count_words += size + len(WORDS.findall(header))
                attempts += 1
            body = f"Document ID {identifier}\nArchive access {221000+seq} · {day}\n\n" + "\n\n".join(sections) + "\n"
            kind = "matched_noise" if NEAR_MATCH.search(body) else "ambient"
            output_entries.append(entry(output, path, number, identifier, kind, "openFDA public reference archive", body,
                                        source_ids))

    return output_entries


def build(core, output, root=ROOT):
    core, output = system_path(core), system_path(output)
    if (output / "index.json").exists():
        raise FileExistsError("Use a new output directory for a corpus build")
    pinned = read_json(root / "core_corpus_lock.json")
    baseline = load(core)
    baseline_hash = digest(encode(baseline))
    if baseline_hash != pinned["corpus_sha256"]:
        raise ValueError("The input is not the pinned core corpus")
    files, continuation = create_packets()
    later = publish_packets(output, files)
    archives = archive_expansion(output, baseline, later, root)
    for row in baseline["records"]:
        path = f"round_{row['round']}/{row['path']}"
        source = core / "rounds" / path
        destination = output / "rounds" / path
        if digest(source.read_bytes()) != row["sha256"]:
            raise ValueError(f"Corrupt core exhibit {row['path']}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
    unlocks = unlock_entries(output, first=CORE_ROUNDS + 1)
    records = [*baseline["records"], *(asdict(row) for row in (*later, *archives, *unlocks))]
    records.sort(key=lambda row: (row["round"], row["path"]))
    if len({row["path"] for row in records}) != len(records):
        raise ValueError("Expanded archive contains per-file projection collisions")
    index = {
        "records": records, "chains": baseline["chains"], "long": continuation,
        "core_sha256": baseline_hash,
        "expansion_counts": list(EXPANSION_COUNTS),
        "probe_ceiling": sum(sum(x.values()) for x in QUOTAS),
    }
    data = encode(index)
    write_atomic(output / "index.json", data)
    write_atomic(output / "corpus.sha256", (digest(data) + "\n").encode())
    return index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("core", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    index = build(args.core, args.output)
    total = len(index["records"])
    print(encode({"files": total, "sha256": digest(encode(index)), "core_sha256": index["core_sha256"]}).decode(),
          end="")


if __name__ == "__main__":
    main()
