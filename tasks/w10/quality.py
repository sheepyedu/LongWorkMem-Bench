"""Measure corpus diversity, public-data coverage and the staged evidence topology."""

from argparse import ArgumentParser
from collections import defaultdict
from hashlib import blake2b
from itertools import combinations
import json
from pathlib import Path
import random
import re

from . import case as c
from .admission import graph_report
from .corpus import Corpus, statistics_for

WORD = re.compile(r"[a-z]+(?:[-'][a-z]+)?",re.IGNORECASE)
MASK = (1 << 64) - 1
SKETCH_LENGTH = 32


def shingles(text):
    """Five-word shingles from prose after removing document metadata headers."""
    body = text.partition("\n\n")[2] or text
    words = WORD.findall(body.lower())
    return {int.from_bytes(blake2b(" ".join(words[i:i+5]).encode(),digest_size=8).digest(),"little")
            for i in range(max(0,len(words)-4))}


def prose_similarity(corpus):
    rng = random.Random(c.SEED)
    permutations = [(rng.getrandbits(64)|1,rng.getrandbits(64)) for _ in range(SKETCH_LENGTH)]
    signatures = []
    for record in corpus.rows.values():
        if Path(record.path).suffix not in {".md",".eml"}:
            continue
        features = shingles(corpus.content(record).decode())
        if features:
            signatures.append(tuple(min((shift + value*slope)&MASK for value in features)
                                    for slope,shift in permutations))
    similarities = sorted(sum(x==y for x,y in zip(left,right))/SKETCH_LENGTH
                          for left,right in combinations(signatures,2))
    p95 = similarities[int(len(similarities)*.95)-1] if similarities else None
    return dict(signature_count=len(signatures),sketch_size=SKETCH_LENGTH,
                comparisons=len(similarities),five_word_minhash_p95=p95)


def assess(corpus, encoder=None):
    digests = defaultdict(list)
    for doc in corpus.rows.values():
        digests[doc.digest].append(doc.id)
    duplicates = [ids for ids in digests.values() if len(ids)>1]
    return {
        **statistics_for(corpus,encoder),
        "untagged_prose_similarity":prose_similarity(corpus),
        "core_chains":graph_report(corpus),
        "duplicated_content_by_record":duplicates,
    }


def main():
    args = ArgumentParser(description=__doc__)
    args.add_argument("corpus",type=Path)
    args.add_argument("--tokenize",action="store_true")
    args = args.parse_args()
    encoder = None
    if args.tokenize:
        import tiktoken
        encoder = tiktoken.get_encoding("o200k_base")
    print(json.dumps(assess(Corpus.load(args.corpus,verify=True),encoder),indent=2))


if __name__ == "__main__":
    main()
