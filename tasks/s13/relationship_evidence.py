"""Find dated issuer passages supporting supply-chain links without inferring them from later returns."""

import json
import re
from collections import defaultdict
from pathlib import Path
from .wire_stream import company_mentions
from .sources import TICKERS, PEERS

TERMS = re.compile(
    r"customer|vendor|supplier|competitor|competition|partner|supply agreement|subcontract|distribution agreement",
    re.I,
)


def inventory(root):
    evidence = defaultdict(list)
    peers = {s for g in PEERS.values() for s in g}
    for s in TICKERS[:16]:
        for f in sorted((root / "filings" / s).glob("*/sections.json")):
            doc = json.loads(f.read_text())
            if not doc["filed"] or doc["filed"] > "2026-11-30":
                continue
            for i, body in enumerate(doc["sections"]):
                for line in re.split(r"(?<=[.!?]) +|\n", body):
                    if not TERMS.search(line):
                        continue
                    for peer in set(company_mentions(line)) & peers:
                        if len(evidence[s, peer]) < 3:
                            evidence[s, peer].append(
                                dict(
                                    accession=doc["accession"],
                                    section=i,
                                    first_known=doc["asof"],
                                    passage=line,
                                    source="https://companiesmarketcap.com"
                                    + doc["source"],
                                )
                            )
    rows = [
        dict(issuer=s, peer=peer, evidence=v)
        for (s, peer), v in sorted(evidence.items())
    ]
    (root / "chain-evidence.json").write_text(json.dumps(rows, indent=2))
    return rows


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    print(len(inventory(p.parse_args().root)))
