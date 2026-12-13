"""Pin Nasdaq-indexed story IDs as discovery metadata; identifiers alone never count as news articles."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import pyarrow.parquet as pq
from .sources import TICKERS, PEERS, snapshot


def catalog(root):
    base = root / "official/newssets"
    name = "AlphaDojo/dojo_stock_news"
    info = json.loads(
        snapshot(base, "dojo-index", "https://huggingface.co/api/datasets/" + name)
    )
    url = f"https://huggingface.co/datasets/{name}/resolve/{info['sha']}/data.parquet?download=true"
    snapshot(base, "dojo-file", url)
    universe = set(TICKERS) | {s for group in PEERS.values() for s in group}
    p = root / "news-cc"
    p.mkdir(exist_ok=True)
    seen = set()
    with (p / "nasdaq-catalog.jsonl").open("w") as out:
        table = pq.ParquetFile(base / "dojo-file/response")
        for batch in table.iter_batches(
            columns=["url", "publish_date", "title", "on_symbol_json", "publisher"]
        ):
            for r in batch.to_pylist():
                try:
                    syms = {
                        e["symbol"].upper() for e in json.loads(r["on_symbol_json"])
                    } & universe
                    day = (
                        datetime.strptime(r["publish_date"], "%b %d, %Y")
                        .date()
                        .isoformat()
                    )
                except (KeyError, TypeError, ValueError):
                    continue
                url = r["url"]
                if (
                    not syms
                    or not url
                    or url in seen
                    or not "2025-05-30" <= day <= "2026-11-30"
                ):
                    continue
                seen.add(url)
                print(
                    json.dumps(
                        dict(
                            url=url,
                            day=day,
                            symbols=sorted(syms),
                            title=r["title"],
                            source=r["publisher"],
                        )
                    ),
                    file=out,
                )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    catalog(p.parse_args().root)
