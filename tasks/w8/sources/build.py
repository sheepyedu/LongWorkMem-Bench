"""Freeze public CBP decisions and their attested links. The office runs fully offline."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
from urllib.request import urlopen

HERE = Path(__file__).parent
CORE = {
    "classification": """H050119 N039198 N039199 N028675 N028676 N012971 N006180 N004747 N006716
        H022164 N018805 084717 963377 964539 562628 964937 L89257 083005""".split(),
    "origin": """H302801 H287548 H301910 H304677 H219519 H018467 N303008 H114395 H185775 H175415
        H241146 H311606 N308714 N308544 H015324 735315 734213 734050""".split(),
}
FLIPS = [
    (
        "H050119",
        "HQ-215",
        "Partial replacement",
        "Change the coverage to Aster 41 and 47; 61 and 67 retain the port holding.",
    ),
    (
        "H022164",
        "HQ-131",
        "Retail grouping",
        "The Meridian schedule admits a fitted service set only with a single maintenance operation; a second independent operation removes the concession.",
    ),
    (
        "H301910",
        "HQ-102 / HQ-318",
        "Origin test",
        "Meridian requires both an independent compiled image and optical acceptance at Arden; loading an existing binary fails.",
    ),
    (
        "H302801",
        "HQ-402",
        "Reconsideration",
        "An authenticated production certificate reinstates the older Aster-41 position alone, with an express refund window.",
    ),
    (
        "H304677",
        "AN-210 / NY-231",
        "Additional duty",
        "The measured-sensor concession ends on Day 210. A separate closed-loop relief remains open by product scope.",
    ),
]
EXCLUDE = re.compile(
    r"\b(?:firearm|weapon|rifle|pistol|ammunition|explosive|munitions|pathogen|virus|toxin|missile|detonator)s?\b",
    re.I,
)


def clean(raw):
    raw = raw.replace("\r\n", "\n").replace("\r", "\n").replace("\x0b", "\n")
    return "\n\n".join(" ".join(x.split()) for x in raw.split("\n") if x.strip())


def sections(raw):
    """Use trade facts and legal reasoning, omitting personal addresses and boilerplate."""
    t = clean(raw)
    start = re.search(r"(?im)^(?:FACTS|FACTS AND ARGUMENTS|BACKGROUND)\s*[:.]?", t)
    if start:
        t = t[start.start() :]
    else:
        sal = re.search(r"(?im)^(?:Dear |Sir[ :]|To whom it may concern)", t)
        if sal:
            t = t[sal.end() :].partition("\n\n")[2]
    end = re.search(
        r"(?im)^(?:Sincerely|Yours (?:truly|sincerely)|This ruling is being issued)", t
    )
    return t[: end.start()].strip() if end else t.strip()


def make(cache):
    raw = {p.stem: json.loads(p.read_text()) for p in sorted(cache.glob("*.json"))}
    needed = set(sum(CORE.values(), []))
    for rid in needed - raw.keys():
        with urlopen("https://rulings.cbp.gov/api/ruling/" + rid, timeout=25) as fh:
            raw[rid] = json.load(fh)
    catalogue = {}
    graph = []
    for rid, row in raw.items():
        if row.get("rulingNumber", "").upper() != rid or not row.get("text"):
            continue
        t = sections(row["text"])
        if rid not in needed and (
            EXCLUDE.search(row.get("subject") or "") or EXCLUDE.search(t)
        ):
            continue
        if len(t.split()) < 90 and rid not in needed:
            continue
        catalogue[rid] = {
            "title": clean(row.get("subject") or rid),
            "date": row["rulingDate"][:10],
            "text": t,
            "url": "https://rulings.cbp.gov/api/ruling/" + rid,
        }
    for chain, members in CORE.items():
        for rid in members:
            text = catalogue[rid]["text"]
            for dest in members:
                m = re.search(r"\b" + dest + r"\b", text, re.I) if dest != rid else None
                if not m:
                    continue
                kind = {
                    ("H050119", "N039198"): "modifies",
                    ("H050119", "N039199"): "revokes",
                    ("H022164", "N018805"): "affirms",
                }.get((rid, dest), "cites")
                at = m.start()
                if kind != "cites":
                    alt = list(
                        re.finditer(
                            r"\b"
                            + dest
                            + r"\b[^\n]{0,90}\b(?:modified|revoked|affirmed)\b",
                            text,
                            re.I,
                        )
                    )
                    if alt:
                        at = alt[-1].start()
                graph.append(
                    dict(
                        track=chain,
                        source=rid,
                        target=dest,
                        relation=kind,
                        locator=text[max(0, at - 55) : at + 100].replace("\n", " "),
                    )
                )
    if not needed <= catalogue.keys():
        raise ValueError(str(needed - catalogue.keys()))
    encoded = json.dumps(catalogue, sort_keys=True, ensure_ascii=False).encode()
    (HERE / "comparative-records.json.gz").write_bytes(gzip.compress(encoded, mtime=0))
    manifest = {
        "source": "US Customs and Border Protection, CROSS public ruling bodies",
        "tracks": CORE,
        "edges": graph,
        "fictional_changes": FLIPS,
        "source_count": len(catalogue),
        "record_sha256": hashlib.sha256(encoded).hexdigest(),
    }
    (HERE / "provenance.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(
        len(catalogue),
        len(graph),
        sum(len(x["text"].split()) for x in catalogue.values()),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("cache", type=Path)
    make(parser.parse_args().cache)
