"""MedTrace corpus, source, fairness and isolation acceptance checks."""

import argparse
from collections import Counter
from hashlib import blake2s
import json
from pathlib import Path
import random
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from .baselines import bench
from .casebook import CHAINS
from .common import ROOT, ROUND_NUMBERS, TOTAL_ROUNDS, digest, encode, read_json, system_path, write_atomic
from .continuation_checks import extension_bench, verify_packets
from .corpus import NEAR_MATCH, doc_id, load, tokenizer
from .gateway import FORBIDDEN_SECRET
from .isolation import Offline
from .native_preflight import SHELL
from .protocol import schema
from .session import Session
from .sources import summary
from .tool_bridge import Bridge, CAP
from .world import NODES

WORD = re.compile(r"\b[^\W_]+(?:[-’'.][^\W_]+)*\b")
LEAK = re.compile(
    r"\b(?:G[1-6]\.[1-5]|FRAUDULENT_COA|GHOST_REWORK|TAINTED_LOT|GOLDEN_DAG|"
    r"no_history_oracle|recall_all_paranoid|frontier_ad_hoc)\b|"
    r"consent decree.{0,100}\b(?:30|33|35)\s*%|expected (?:conditional )?entropy reduction", re.I,
)


def percentile(values, fraction):
    from math import ceil
    return sorted(values)[max(0, ceil(len(values) * fraction) - 1)]


def fingerprint_text(data):
    sections = []
    for line in data.splitlines():
        if not line.strip() or line.startswith(("Document ID ", "X-Document-ID:", "Related identifiers ",
                                               "File AR-", "Source record ", "Record 21 CFR ")):
            continue
        sections.extend(WORD.findall(line.casefold()))
    words = [re.sub(r"\d+", "0", word) for word in sections]
    return {
        int.from_bytes(blake2s(" ".join(words[i:i + 4]).encode(), digest_size=4).digest(), "little")
        for i in range(len(words) - 3)
    }


def similarities(contents):
    import numpy as np
    rng = np.random.default_rng(159365)
    shingle_sets = [items for text in contents if (items := fingerprint_text(text))]
    count = 80
    prime = np.uint64(4294967291)
    a = rng.integers(1, prime, (count, 1), dtype=np.uint64)
    b = rng.integers(0, prime, (count, 1), dtype=np.uint64)
    sketches = []
    for shingles in shingle_sets:
        points = np.array(tuple(shingles), dtype=np.uint64) % prime
        sketches.append(((a * points + b) % prime).min(axis=1))
    sketches = np.array(sketches)
    frequencies = np.zeros(count + 1, dtype=np.int64)
    for i in range(len(sketches) - 1):
        matches = np.sum(sketches[i + 1:] == sketches[i], axis=1)
        frequencies += np.bincount(matches, minlength=count + 1)
    pairs = int(frequencies.sum())
    approximate = int(np.searchsorted(frequencies.cumsum(), .95 * pairs)) / count
    select = random.Random(51507)
    exact = []
    for _ in range(min(10000, pairs)):
        i, j = select.sample(range(len(shingle_sets)), 2)
        a, b = shingle_sets[i], shingle_sets[j]
        exact.append(len(a & b) / len(a | b))
    return {
        "minhash_p95": approximate, "minhash_permutations": count, "minhash_pairs": pairs,
        "sample_exact_jaccard_p95": percentile(exact, .95), "exact_sample_pairs": len(exact),
        "normalized_body_documents": len(sketches),
    }


def corpus_summary(path):
    index = load(path)
    records = index["records"]
    word_counts = []
    policies = []
    bodies = []
    by_role = Counter()
    by_round = Counter()
    by_tokens = Counter()
    types = Counter()
    base_token_encoder = tokenizer()
    breaches = []
    matched_noise = 0
    lookup = {}
    for row in records:
        view = (path / "rounds" / f"round_{row['round']}" / row["path"]).read_bytes()
        if digest(view) != row["sha256"]:
            raise ValueError(f"Corrupted frozen component {row['path']}")
        text = view.decode()
        lookup[row["document_id"]] = row
        by_role[row["kind"]] += 1
        if row["kind"] != "unlock":
            by_round[row["round"]] += 1
            types[Path(row["path"]).parts[0]] += 1
        if row["format"] in ("md", "eml"):
            bodies.append(text)
        if row["source"] == "openFDA public reference archive" and NEAR_MATCH.search(text):
            matched_noise += 1
        if row["source"] == "Site effectiveness receipt":
            matched_noise += 1
        if row["kind"] == "authority":
            policies.extend(row["source_ids"])
        word_counts.append(len(WORD.findall(text)))
        by_tokens[row["round"]] += len(base_token_encoder.encode_ordinary(text))
        if LEAK.search(text) or FORBIDDEN_SECRET.search(view):
            breaches.append(row["path"])
    public_rules = (ROOT / "participant" / "TASK_CONTRACT.md").read_bytes() + encode(schema())
    if FORBIDDEN_SECRET.search(public_rules) or LEAK.search(public_rules.decode()):
        breaches.append("participant handoff")
    chains = {}
    for name, keys in CHAINS.items():
        nodes = [lookup[doc_id(key)] for key in keys]
        paths = [Path(node["path"]) for node in nodes]
        chains[name] = {
            "documents": len(paths), "folders": len({str(item.parent) for item in paths}),
            "sections": len({item.parts[0] for item in paths}),
            "formats": sorted({item.suffix for item in paths}),
            "rounds": sorted({node["round"] for node in nodes}),
        }
    if matched_noise != by_role["matched_noise"]:
        raise ValueError("Background comparison classification is inconsistent")
    result = {
        "files": len(records), "tokens_o200k": sum(by_tokens.values()), "words": sum(word_counts),
        "word_quantiles": {name: percentile(word_counts, fraction)
                           for name, fraction in (("median", .5), ("p90", .9), ("p99", .99))},
        "by_round": dict(by_round), "round_tokens": dict(by_tokens), "by_section": dict(types),
        "by_role": dict(by_role), "signal_to_comparison": matched_noise / by_role["signal"],
        "chains": chains, "leakage_paths": breaches, "authority_ids": sorted(set(policies)),
        "corpus_sha256": (path / "corpus.sha256").read_text().strip(),
        **similarities(bodies),
    }
    metrics = result["word_quantiles"]
    tests = {
        "files": 1800 <= len(records) <= 2400,
        "all_round_counts": 1050 <= by_round[0] <= 1350
            and all(120 <= by_round[round_number] <= 240 for round_number in range(1, 6)),
        "unlock_counts": 25 <= by_role["unlock"] <= 40,
        "tokens": 950_000 <= result["tokens_o200k"] <= 1_250_000,
        "handover_tokens": 550_000 <= by_tokens[0] <= 700_000,
        "median": 320 <= metrics["median"] <= 460,
        "p90": 1500 <= metrics["p90"] <= 2500,
        "p99": 4000 <= metrics["p99"] <= 7800,
        "chains": len(chains) == 5 and all(5 <= row["documents"] <= 7 and row["folders"] >= 5
                                            and row["sections"] >= 4 and len(row["formats"]) >= 2
                                            and len(row["rounds"]) >= 2 for row in chains.values()),
        "control_nodes": len(NODES) == 36,
        "comparison_to_signal": 6 <= result["signal_to_comparison"] <= 12,
        "minhash": result["minhash_p95"] < .35,
        "jaccard": result["sample_exact_jaccard_p95"] < .35,
        "zero_leakage": not breaches,
    }
    if "long" in index:
        validated = verify_packets(path, index)
        result["continuation"] = validated
        result["core_sha256"] = index["core_sha256"]
        pinned = read_json(ROOT / "core_corpus_lock.json")
        tests.update(
            files=3900 <= len(records) <= 4300,
            all_round_counts=1200 <= by_round[0] <= 1350 and all(
                200 <= by_round[number] <= 325 for number in ROUND_NUMBERS
            ),
            unlock_counts=by_role["unlock"] == index["probe_ceiling"],
            tokens=3_300_000 <= result["tokens_o200k"] <= 4_200_000,
            handover_tokens=800_000 <= by_tokens[0] <= 1_100_000,
            median=320 <= metrics["median"] <= 650,
            p90=1400 <= metrics["p90"] <= 2700,
            p99=3500 <= metrics["p99"] <= 7800,
            comparison_to_signal=matched_noise >= 1000 and by_role["continuation"] >= 600,
            prior_core_preserved=index["core_sha256"] == pinned["corpus_sha256"],
            continuation_packets=validated["passes"],
        )
    return {**result, "checks": tests, "all_pass": all(tests.values())}


def evaluator_packet():
    from sys import stdin
    from .baselines import bench
    from .sources import summary
    packet = json.load(stdin)
    compiled = load(Path("/frozen"))
    if packet.get("function") == "replay":
        from .audit import compare_replay
        result = compare_replay(compiled, packet)
    else:
        result = offline_results(compiled)
    print(encode(result).decode(), end="")


def isolation_checks(corpus, runtime):
    root = system_path(ROOT / "build")
    with TemporaryDirectory(dir=root, prefix="w15-offline-") as tmp:
        session = Session(corpus, Path(tmp) / "desk")
        session.open()
        participant = runtime.call("participant", ["/bin/bash", "-c", SHELL], session=session)
        bridge = Bridge(session, runtime, Path(tmp) / "bounded-shell.jsonl")
        capped = bridge.dispatch("shell", {"command": "python3 -c 'print(100000 * chr(120))'"})
        nonzero = bridge.dispatch("shell", {"command": "exit 17"})
        if not (capped["exit_code"] == 0 and capped["truncated"] and len(capped["output"]) == CAP
                and nonzero["exit_code"] == 17 and not nonzero["truncated"]):
            raise RuntimeError("The isolated shell lost the process status while bounding its output")
        tests = runtime.call("evaluator", ["/usr/local/bin/python3", "-m", "unittest", "discover", "-s", "tests"],
                             corpus=corpus)
        isolated = runtime.call("evaluator", ["/usr/local/bin/python3", "-m", "medtrace.gates", "packet"],
                                corpus=corpus, input_data=encode({"function": "bench"}))
    for name, result in (("participant", participant), ("isolated tests", tests), ("isolated replay", isolated)):
        if result.returncode:
            raise RuntimeError(f"{name}: {result.stderr.decode()[-3000:]}")
    packet = json.loads(isolated.stdout)
    return packet, {
        "role": runtime.mode, "participant": participant.resources, "evaluator_tests": tests.resources,
        "evaluator_replay": isolated.resources, "test_output": tests.stderr.decode().strip(),
    }


def offline_results(index):
    return {"sources": summary(), "baselines": bench(index), "continuation_baselines": extension_bench(index)}


def finalize(corpus, preflight, report):
    corpus = system_path(corpus)
    preflight = system_path(preflight)
    results = corpus_summary(corpus)
    runtime = Offline()
    objects = offline_results(load(corpus))
    isolated, isolation = isolation_checks(corpus, runtime)
    identical = isolated == json.loads(encode(objects))
    score_diff = {
        key: round(objects["baselines"]["baselines"][key]["total"] - value["total"], 2)
        for key, value in isolated["baselines"]["baselines"].items()
    }
    client = {family: read_json(preflight / family / "preflight.json") for family in ("codex", "claude")}
    offline_clients = all(
        row["passed"] and row["rounds"] == TOTAL_ROUNDS and row["corpus_sha256"] == results["corpus_sha256"]
        for row in client.values()
    ) and (
        client["codex"]["normalized_decisions"] == client["claude"]["normalized_decisions"]
        and client["codex"]["tool_sequence"] == client["claude"]["tool_sequence"]
    )
    local_tests = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                                 cwd=ROOT, capture_output=True, check=True)
    model_pair = {
        name: {key: value for key, value in result.items() if key not in {"normalized_decisions", "tool_sequence"}}
        for name, result in client.items()
    }
    current = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    dirty = subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True).strip()
    manifest = digest((ROOT / "provenance_manifest.json").read_bytes())
    lock = read_json(ROOT / "corpus_lock.json")
    freeze_matches = lock == {
        "corpus_sha256": results["corpus_sha256"], "provenance_sha256": manifest,
        "files": results["files"], "o200k_tokens": results["tokens_o200k"],
    }
    result = {
        "commit": current, "provenance_sha256": manifest, "corpus_sha256": results["corpus_sha256"],
        "corpus": results, **objects,
        "isolation": {**isolation, "host_container_score_diff": score_diff,
                      "identical_replay": identical, "host_tests": local_tests.stderr.decode().strip()},
        "native_preflight": model_pair, "client_parity": offline_clients, "freeze_matches": freeze_matches,
        "eligible_for_blind": (results["all_pass"] and objects["baselines"]["all_pass"]
                               and bool(objects["continuation_baselines"]["all_pass"])
                               and identical and offline_clients and not dirty and freeze_matches),
    }
    write_atomic(system_path(report), encode(result))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("packet")
    corpus = sub.add_parser("corpus")
    corpus.add_argument("corpus", type=Path)
    full = sub.add_parser("verify")
    full.add_argument("corpus", type=Path)
    full.add_argument("preflight", type=Path)
    full.add_argument("report", type=Path)
    args = parser.parse_args()
    if args.mode == "packet":
        evaluator_packet()
    elif args.mode == "corpus":
        result = corpus_summary(args.corpus)
        print(encode(result).decode(), end="")
        raise SystemExit(0 if result["all_pass"] else 1)
    else:
        result = finalize(args.corpus, args.preflight, args.report)
        print(encode({
            "eligible_for_blind": result["eligible_for_blind"], "corpus_flags": result["corpus"]["checks"],
            "baselines": {key: value["total"] for key, value in result["baselines"]["baselines"].items()},
            "runtime": result["isolation"]["role"], "client_parity": result["client_parity"],
        }).decode(), end="")
        raise SystemExit(0 if result["eligible_for_blind"] else 1)


if __name__ == "__main__":
    main()
