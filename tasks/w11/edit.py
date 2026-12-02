"""Select complete grounded evidence paragraphs for a frozen, offline office edition."""

import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
from .authoring import assignment, documents, opening, prompt, supplements
from .archive import stable_seed


def extracts(text):
    return [
        re.sub(r"^\s*(?:\*\*[^*]*\*\*\s*|\d+[.)]\s+)", "", p).strip()
        for p in re.split(r"\n\s*\n|\n(?=[A-Z])", text)
        if p.strip()
    ]


def vetted(paragraph, record, source):
    r = record
    ids = set(re.findall(r"\bF-[0-9A-F]{8}\b", paragraph))
    if ids != {r.invoice}:
        return ""
    if re.search(
        r"legacy|old version|new version|\bLEG-|post.cutover|renamed|\bNX-[\dA-F]|\bM[1-6]\b|"
        r"hidden truth|rubric|scorecard|gross_usd|verified_booked|source data|row provided|"
        r"(?:does not|did not|fails? to) (?:match|reconcile|balance)|overcharg|unexplained (?:variance|difference)",
        paragraph,
        re.I,
    ):
        return ""
    if any(x != r.mark for x in re.findall(r"SKU-\d+", paragraph)):
        return ""
    amounts = {
        r.units,
        r.list_usd,
        r.allowance,
        r.freight,
        r.gross,
        r.examined,
        r.rejected,
        r.units - r.examined,
        r.examined - r.rejected,
        r.units - r.rejected,
        r.units * r.list_usd,
        r.units * r.list_usd - r.allowance,
    }
    for value in re.findall(r"(?:USD\s*|\$)(\d[\d,]*(?:\.\d+)?)", paragraph):
        try:
            if float(value.strip(",").replace(",", "")) not in amounts:
                return ""
        except ValueError:
            return ""
    # Retain evidence-bearing testimony. Editorial assurances with no source
    # fact add length without informing this file's reconciliation.
    facts = (
        r.buyer,
        r.principal,
        r.component,
        r.station,
        r.carrier,
        r.destination,
        r.technician,
    )
    paragraph = " ".join(
        s
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", paragraph)
        if re.search(r"\d", s) or any(f in s for f in facts)
    )
    if r.invoice not in paragraph:
        return ""
    if source not in paragraph:
        paragraph = f"{source}, {r.invoice}. " + paragraph
    return paragraph


def options(r, source, text):
    phrases = [
        f"{source} records {r.invoice} at USD {r.gross:,}.",
        f"{r.invoice} covers {r.units} units.",
        f"{r.invoice} lists {r.buyer}.",
        f"{r.invoice} discharged in {r.destination}.",
        f"Freight on {r.invoice}: USD {r.freight:,}.",
        f"{r.invoice} — {r.day}.",
    ]
    opts = [(s, 0) for s in phrases]
    if text:
        sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", text)
        # Prefixes end with complete sentences and keep the historical invoice attached.
        for end in range(1, len(sentences) + 1):
            s = " ".join(sentences[:end])
            if r.invoice in s and len(s.split()) >= 10:
                opts.append((s, len(s.split())))
                # Add a signed source field only when the narrative has omitted it.
                if str(r.account) not in s:
                    opts.append(
                        (
                            s
                            + f" The advice designates collection account {r.account}.",
                            len(s.split()),
                        )
                    )
                if r.batch not in s:
                    opts.append(
                        (
                            s + f" The supporting package is stamped {r.batch}.",
                            len(s.split()),
                        )
                    )
                if r.station not in s and r.destination not in s:
                    opts.append(
                        (
                            s
                            + f" The signed movement connects {r.station} with {r.destination}.",
                            len(s.split()),
                        )
                    )
    return opts


def select(groups, budget):
    # Multiple-choice knapsack, maximizing authored words with exact content volume.
    # A non-selected record contributes nothing. No record contributes twice.
    current = {0: (0, None)}
    for variants in groups:
        updated = current.copy()
        for s, weight in variants:
            length = len(s.split())
            for before, (score, trail) in current.items():
                size = before + length
                if size <= budget and (
                    size not in updated or score + weight > updated[size][0]
                ):
                    updated[size] = (score + weight, (trail, s))
        current = updated
    if budget not in current:
        return None
    score, trail = current[budget]
    selected = []
    while trail is not None:
        trail, s = trail
        selected.append(s)
    return score, selected[::-1]


def compile_pack(cache, dest):
    packed = {}
    missing = []
    coverage = Counter()
    for e, n, signal in documents():
        head = opening(e)
        budget = n - len(head.split())
        groups = []
        source_names = []
        batches = assignment(e, budget, signal)
        base_count = len(batches)
        for batch_no, batch in enumerate(batches + supplements(e, budget, signal)):
            name = sha256(prompt(e, batch).encode()).hexdigest()
            path = cache / (name + ".json")
            if not path.is_file():
                if batch_no < base_count:
                    missing.append((e.label, "missing draft", name))
                continue
            paras = extracts(json.loads(path.read_text())["output"])
            for source, r in batch:
                best = max((vetted(p, r, source) for p in paras), key=len, default="")
                groups.append(options(r, source, best))
                source_names.append((source, r))
        if any(row[0] == e.label for row in missing):
            continue
        result = select(groups, budget)
        if not result or result[0] < budget * 0.65:
            missing.append(
                (
                    e.label,
                    "insufficient grounded prose",
                    budget,
                    result[0] if result else 0,
                )
            )
            continue
        authored, paras = result
        # The cited authority remains verbatim. Case mail keeps its envelope and
        # intake body together. Minutes put the decision among contemporaneous exhibits.
        segments = [head, *paras]
        if e.suffix == "md" and len(segments) > 3:
            segments.remove(head)
            k = 1 + stable_seed(e.label) % (len(segments) - 1)
            initial, _, ruling = head.partition("\n")
            segments.insert(k, ruling.strip())
            segments.insert(0, initial)
        packed[e.label] = "\n\n".join(s for s in segments if s) + "\n"
        if len(packed[e.label].split()) != n:
            raise ValueError(e.label)
        coverage["authored"] += authored
        coverage["target"] += budget
    if missing:
        dest.with_suffix(".gaps.json").write_text(json.dumps(missing, indent=2))
        return {"complete": False, "compiled": len(packed), "gaps": len(missing)}
    dest.parent.mkdir(exist_ok=True, parents=True)
    dest.write_bytes(
        gzip.compress(
            json.dumps(packed, ensure_ascii=False, sort_keys=True).encode(), mtime=0
        )
    )
    return {"complete": True, "documents": len(packed), "coverage": coverage}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("dest", type=Path)
    args = p.parse_args()
    print(json.dumps(compile_pack(args.cache, args.dest)))
