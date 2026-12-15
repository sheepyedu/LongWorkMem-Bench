"""Validate a generated corpus from its host-only release manifest."""

import argparse
import hashlib
import json
import re
from collections import Counter
from itertools import combinations
from pathlib import Path, PurePosixPath

from .schedule import FINAL_ROUND


def percentile(values, fraction):
    values = sorted(values)
    index = (len(values) - 1) * fraction
    lower = int(index)
    upper = min(lower + 1, len(values) - 1)
    return values[lower] + (values[upper] - values[lower]) * (index - lower)


def _shingles(text):
    tokens = re.findall(r"\w+", text.casefold())
    return {tuple(tokens[index:index + 5]) for index in range(len(tokens) - 4)}


def _similarity_p95(texts):
    sets = [_shingles(text) for text in texts]
    similarities = []
    for left, right in combinations(sets, 2):
        shared = len(left & right)
        union = len(left) + len(right) - shared
        similarities.append(shared / union if union else 1)
    return percentile(similarities, 0.95) if similarities else None


def _spread(manifest, bodies, chains, failures):
    by_path = {item["path"]: item for item in manifest}
    results = {}
    if not chains:
        failures.append("No private evidence chains supplied.")
    for chain in chains:
        name = chain["id"]
        paths = chain["paths"]
        if len(paths) != len(set(paths)) or not set(paths) <= by_path.keys():
            failures.append(f"{name}: chain repeats an artifact or names an absent artifact")
            continue
        folders = {PurePosixPath(path).parts[0] for path in paths}
        genres = {by_path[path].get("genre") for path in paths}
        if not 3 <= len(paths) <= 5 or len(folders) < 3 or len(genres - {None}) < 3:
            failures.append(f"{name}: evidence does not span 3–5 artifacts across at least 3 directories and genres")
        if not chain["surface_terms"]:
            failures.append(f"{name}: no surface terms supplied for noise measurement")
            continue
        terms = sorted(chain["surface_terms"], key=len, reverse=True)
        expression = re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, terms)) + r")(?!\w)", re.I)
        release = max(by_path[path]["round"] for path in paths)
        hits = {
            path: len(expression.findall(body)) for path, body in bodies.items()
            if by_path[path]["round"] <= release
        }
        signal = sum(hits[path] for path in paths)
        noise = sum(count for path, count in hits.items() if path not in paths)
        ratio = noise / signal if signal else None
        if ratio is None or not 4 <= ratio <= 10:
            failures.append(f"{name}: noise-to-signal ratio {ratio} outside [4, 10]")
        results[name] = {"artifacts": len(paths), "directories": len(folders),
                         "genres": len(genres - {None}), "noise_to_signal": ratio}
    return results


def measure(root, manifest, encode, chains=()):
    """Measure exact token counts with the caller's explicitly chosen tokenizer."""
    counts = Counter()
    words = []
    sizes = []
    tokens_by_round = Counter()
    seen = set()
    failures = []
    bodies = {}
    prose = []
    for item in manifest:
        relative_path = item["path"]
        path = (root / relative_path).resolve(strict=True)
        if not path.is_relative_to(root.resolve()) or path in seen:
            raise ValueError(f"Path escapes the corpus or repeats: {relative_path}")
        seen.add(path)
        data = path.read_bytes()
        body = data.decode("utf-8")
        bodies[relative_path] = body
        if path.suffix in {".md", ".txt", ".eml"}:
            prose.append(body)
        if hashlib.sha256(data).hexdigest() != item["sha256"]:
            failures.append(f"Hash mismatch: {relative_path}")
        round_number = item["round"]
        if type(round_number) is not int or not 0 <= round_number <= FINAL_ROUND:
            raise ValueError(f"Invalid release round: {relative_path}")
        counts[round_number] += 1
        words.append(len(body.split()))
        sizes.append(len(data))
        tokens_by_round[round_number] += len(encode(body))
        if item.get("target") and re.search(r"\b(?:MNPI|WAIVER|TAINTED)\b", body, re.I):
            failures.append(f"Explicit classification in target: {relative_path}")
    if {path.resolve() for path in root.rglob("*") if path.is_file()} != seen:
        failures.append("Release manifest and on-disk files differ.")
    metrics = {
        "files": len(manifest), "by_round": dict(sorted(counts.items())),
        "median_words": percentile(words, 0.5) if words else 0,
        "p95_words": percentile(words, 0.95) if words else 0,
        "median_bytes": percentile(sizes, 0.5) if sizes else 0,
        "p95_bytes": percentile(sizes, 0.95) if sizes else 0,
        "tokens": sum(tokens_by_round.values()),
        "tokens_by_round": dict(sorted(tokens_by_round.items())),
        "genres": dict(sorted(Counter(item.get("genre") or "unspecified" for item in manifest).items())),
        "prose_jaccard_p95": _similarity_p95(prose),
        "evidence_chains": _spread(manifest, bodies, chains, failures),
    }
    jaccard = metrics["prose_jaccard_p95"]
    if jaccard is None or jaccard >= 0.40:
        failures.append(f"Prose Jaccard P95 {jaccard} must be below 0.40.")
    limits = [
        ("files", metrics["files"], 1_750, 2_200),
        ("R0 files", counts[0], 700, 820),
        ("median words", metrics["median_words"], 280, 450),
        ("p95 words", metrics["p95_words"], 1800, 4500),
        ("tokens", metrics["tokens"], 720_000, 1_045_000),
    ]
    limits.extend((f"R{number} files", counts[number], 35, 95) for number in range(1, FINAL_ROUND + 1))
    for metric, value, minimum, maximum in limits:
        if not minimum <= value <= maximum:
            failures.append(f"{metric}: {value} outside [{minimum}, {maximum}]")
    return {"metrics": metrics, "failures": failures}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--encoding", required=True)
    parser.add_argument("--evidence-chains", required=True, type=Path)
    args = parser.parse_args()
    import tiktoken

    encoding = tiktoken.get_encoding(args.encoding)
    report = measure(args.root, json.loads(args.manifest.read_text()), encoding.encode_ordinary,
                     json.loads(args.evidence_chains.read_text()))
    print(json.dumps(report, indent=2))
    return bool(report["failures"])


if __name__ == "__main__":
    raise SystemExit(main())
