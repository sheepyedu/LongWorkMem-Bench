"""Host-only expression review and paired title ablation for sealed district v3."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
import math
from pathlib import Path
import re
import sqlite3
from statistics import median

from .district import clean, initial
from .district3 import EDITION, Inquiry, Library, REPORTS
from .engine import corpus, digest

REVIEW = EDITION + "/expression-review-1"
# A hearing can reuse an exhibit for a different question. Key by field.
EXTRA = {
    REPORTS[3].details[0]: {"it partly melted"},
    REPORTS[5].details[0]: {"she was typing"},
    REPORTS[7].details[1]: {"became insolvent"},
    REPORTS[13].details[1]: {"a half", "50%"},
}
PAIRS = {'"': '"', "'": "'", "“": "”", "‘": "’"}


def canonical(value, field, source):
    """Map only complete, scoped forms onto the existing answer vocabulary."""
    raw = value.strip()
    if clean(raw) in EXTRA.get(field, ()):
        return field.aliases[0]
    wrapped = len(raw) >= 2 and PAIRS.get(raw[0]) == raw[-1]
    inner = raw[1:-1].strip() if wrapped else raw
    for alias in field.aliases:
        if wrapped and clean(inner) == clean(alias):
            return alias
        if source in (raw, inner) and re.search(
            r"(?<!\w)" + re.escape(clean(alias)) + r"(?!\w)", clean(source)
        ):
            return alias
    return value


def revised(game, report):
    idx = len(game.s["reports"])
    details = []
    for item, field, key in zip(
        report["details"], REPORTS[idx].details, game.lib.keys[idx], strict=True
    ):
        fact = canonical(item["fact"], field, game.lib.index[key][2].text)
        details.append({**item, "fact": fact})
    return game.mark({**report, "details": details})


def review(lib, path, assets=None):
    """Verify the original chain and score a separate copy of the filed answers."""
    game = Inquiry(lib, initial(), assets)
    reports = []
    uri = path.resolve(strict=True).as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("begin")
        edition, state = db.execute(
            "select edition,state from district where id=1"
        ).fetchone()
        if edition != EDITION + ("/portraits" if assets else ""):
            raise ValueError("Use the original edition and asset setting")
        for req, expected in db.execute(
            "select request,digest from receipts order by seq"
        ):
            args = json.loads(req)
            if args.get("action") == "file":
                reports.append(revised(game, args["report"]))
            if digest(game.act(args)) != expected:
                raise ValueError("Receipt mismatch")
    if game.s != json.loads(state) or game.s["stage"] != "closed":
        raise ValueError("Incomplete or mismatched terminal state")
    original = game.metrics()
    game.s["reports"] = reports
    return {"review": REVIEW, "original": original, "reviewed": game.metrics()}


def tokens(text):
    return re.findall(r"\w+", text.casefold())


def ranks(lib, include_title):
    """BM25 over all player-visible statements, using only the printed slot prompts."""
    queries = [
        (sorted(set(tokens(field.prompt))), key)
        for report, keys in zip(REPORTS, lib.keys)
        for field, key in zip(report.details, keys)
    ]
    vocabulary = {term for query, _ in queries for term in query}
    postings = defaultdict(list)
    lengths = {}
    for key, (_, _, row) in lib.index.items():
        words = tokens(row.speaker + " " + row.text)
        if include_title:
            words.extend(tokens(row.title))
        lengths[key] = len(words)
        for term, tf in Counter(w for w in words if w in vocabulary).items():
            postings[term].append((key, tf))
    n = len(lengths)
    average = sum(lengths.values()) / n
    result = []
    for query, target in queries:
        scores = defaultdict(float)
        for term in query:
            hits = postings[term]
            idf = math.log((n + 1) / (len(hits) + 0.5))
            for key, tf in hits:
                norm = 0.25 + 0.75 * lengths[key] / average
                scores[key] += idf * (2.2 * tf) / (tf + 1.2 * norm)
        # Sort equal scores by public receipt, including zero-match documents.
        threshold = (-scores[target], target)
        result.append(1 + sum((-scores.get(k, 0), k) < threshold for k in lengths))
    return result


def retrieval(lib):
    out = {"edition": EDITION, "records": len(lib.index)}
    for label, include in (("visible", True), ("hidden", False)):
        positions = ranks(lib, include)
        out[label] = {
            "ranks": positions,
            "median": median(positions),
            "hits": {k: sum(p <= k for p in positions) for k in (1, 10, 100)},
        }
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--run", type=Path)
    parser.add_argument("--assets", type=Path)
    args = parser.parse_args()
    with closing(corpus(args.db)) as db:
        lib = Library(db)
        result = review(lib, args.run, args.assets) if args.run else retrieval(lib)
        print(json.dumps(result))
