"""Offline editorial preparation. The benchmark never calls an authoring model."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import urllib.request

from .briefs import dossier_sources
from .dossier import Exhibit, plan, sizes_by_exhibit
from .materials import signal_classes, statute
from .stream import CHANNELS, SPOKEN


def documents():
    exhibits = plan()
    signals = signal_classes(exhibits)
    sizes = sizes_by_exhibit(exhibits)
    for e in exhibits:
        if e.suffix in ("eml", "md", "txt"):
            yield e, sizes[e.label], signals[e.label]
    for window in range(1, 8):
        for col, channel in enumerate(CHANNELS):
            label = ("WAR", "CALL", "HEARING")[col] + f"-{window:02}"
            e = Exhibit(
                window,
                "stream",
                label,
                ("Integration war room", "Customer call desk", "Audit hearing")[col],
                SPOKEN[window - 1][col],
                True,
            )
            yield e, 1200 + (window - 4) * 57 + (col - 1) * 34, "decision"


def opening(e):
    if e.suffix == "eml" and not e.text.startswith("From:"):
        head = f"From: settlement.office@nexus.example\nTo: control@meridian.example\nSubject: {e.label} {e.subject}\n"
    else:
        head = "" if e.text.startswith("From:") else f"{e.label} | {e.subject}\n"
    return (head + e.text + "\n\n" + statute(e)).strip()


def assignment(e, required, signal):
    n = max(3, math.ceil(required / 83))
    sources = dossier_sources(e, n, signal)
    groups = [sources[i : i + 8] for i in range(0, len(sources), 8)]
    return groups


def supplements(e, required, signal):
    from .briefs import archives
    from .archive import stable_seed
    from random import Random

    used = {r.invoice for batch in assignment(e, required, signal) for _, r in batch}
    more = [v for v in archives()[e.window] if v[1].invoice not in used]
    rng = Random(stable_seed(e.label + " archival supplement"))
    rng.shuffle(more)
    count = min(len(more), max(8, math.ceil(required / 60)))
    return [more[k : min(k + 8, count)] for k in range(0, count, 8)]


def prompt(e, records):
    genre = {
        "eml": "correspondence from a named case officer to accounts or technical staff",
        "md": "findings written for the named meeting or technical paper",
        "txt": "numbered evidential recitals for the named deed or agreement",
        "stream": "live remarks from different speakers at this specific meeting",
    }[e.suffix]
    return (
        "Write original English archival material for a fictional merger office. Format it as "
        + genre
        + ". The title is "
        + e.subject
        + ". Here is the sender's already written primary passage. "
        "Do not rewrite or contradict it, and do not decide any live request on their behalf.\n"
        + (e.text[:1000] or statute(e) or e.subject)
        + "\nThe following source rows are other historical consignments in this desk's attachments. "
        "Write one independent substantial paragraph for EACH row, separated by a blank line. "
        "Each paragraph must quote its exact F- invoice number and exhibit label. Work through a concrete "
        "operational point about its verified reconciliation, sampling boundary, document custody or freight. "
        "Every gross has ALREADY been checked: units times list price minus allowance plus freight equals gross, "
        "with exactly ZERO discrepancy in every row. Do not do new arithmetic. The examined and rejected figures "
        "refer to an inspection sample only. There is no refund, change in taxable value or payment reversal for "
        "a rejected sample. Never claim a variance, overcharge, deficiency, implied adjustment or missing money. "
        "If relevant, report a verified amount as already booked and specify the paper trail for a later inquiry. "
        "Make each paragraph about 100 to 140 words. Vary paragraph shape and focus with the evidence. "
        "Preserve figures, business names and units. Never infer a new policy, invent a transaction or "
        "identify which product a pending caller owns. Mention only records supplied. Avoid generic "
        "recommendations, scene setting, headings, 'legacy', 'old version', 'new version', 'renamed', "
        "'post-cutover' and canonical product codes beginning LEG-. Text only.\n"
        + json.dumps(
            [
                {
                    "source": key,
                    "row": asdict(r),
                    "verified_booked_usd": r.gross,
                    "uninspected_units": r.units - r.examined,
                    "passed_in_sample": r.examined - r.rejected,
                    "tie_out": "matched; no cash exception",
                }
                for key, r in records
            ]
        )
    )


def draft(cache, e, group):
    body = prompt(e, group)
    digest = sha256(body.encode()).hexdigest()
    path = cache / (digest + ".json")
    if path.exists():
        return
    request = urllib.request.Request(
        "http://127.0.0.1:19148/v1/chat/completions",
        data=json.dumps(
            {
                "model": "qwen38-flash-next-fp8",
                "messages": [{"role": "user", "content": body}],
                "max_tokens": max(700, 260 * len(group)),
                "temperature": 0.65,
                "chat_template_kwargs": {"enable_thinking": False},
            }
        ).encode(),
        headers={"Content-Type": "application/json"},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=600) as response:
        entry = json.load(response)
    text = entry["choices"][0]["message"]["content"]
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(
        json.dumps(
            {"exhibit": e.label, "output": text, "usage": entry.get("usage", {})}
        )
    )
    tmp.replace(path)


def prepare(cache, jobs, gaps=None):
    cache.mkdir(parents=True, exist_ok=True)
    wanted = (
        {
            row[0]
            for row in json.loads(gaps.read_text())
            if row[1] == "insufficient grounded prose"
        }
        if gaps
        else None
    )
    submissions = []
    for e, n, signal in documents():
        if wanted is not None and e.label not in wanted:
            continue
        method = supplements if gaps else assignment
        for g in method(e, n - len(opening(e).split()), signal):
            submissions.append((e, g))
    failures = []
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = {pool.submit(draft, cache, e, g): e.label for e, g in submissions}
        for n, f in enumerate(as_completed(futures), 1):
            try:
                f.result()
            except Exception as exc:
                failures.append((futures[f], str(exc)))
            if n % 40 == 0:
                print(
                    f"Completed {n}/{len(submissions)} drafts, {len(failures)} unavailable",
                    flush=True,
                )
    if failures:
        raise RuntimeError(failures[:5])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--jobs", type=int, default=6, choices=range(1, 17))
    parser.add_argument("--supplement-gaps", type=Path)
    a = parser.parse_args()
    prepare(a.cache, a.jobs, a.supplement_gaps)
