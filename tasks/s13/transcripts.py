"""Retrieve published call transcripts and retain speaker order and source anchors."""

import argparse
from http.client import IncompleteRead
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta
import json
from pathlib import Path
from bs4 import BeautifulSoup
from .sources import CHAINS, ET, snapshot


def parse(data):
    soup = BeautifulSoup(data, "lxml")
    meta = soup.select_one('meta[property="article:published_time"]')
    if not meta:
        raise ValueError("Missing publication day")
    published = date.fromisoformat(meta["content"][:10])
    # The source supplies a date stamp, not a precise intraday dissemination time.
    asof = datetime.combine(published + timedelta(days=1), time(), ET)
    turns = []
    for speaker in soup.select("[data-transcript-speaker-name]"):
        text = speaker.find_next_sibling("span")
        if text is None:
            continue
        body = " ".join(text.stripped_strings)
        if body:
            turns.append({"speaker": speaker.get_text(strip=True), "body": body})
    if len(turns) < 6:
        raise ValueError("No full set of speaker turns")
    return {
        "published_day": str(published),
        "available_utc": int(asof.timestamp()),
        "turns": turns,
    }


def collect(root):
    root.mkdir(parents=True, exist_ok=True)

    def one(item):
        symbol, year, q = item
        slug = f"{symbol}/{year}-q{q}"
        url = f"https://www.roic.ai/quote/{symbol}/transcripts/{year}-year/{q}-quarter"
        try:
            raw = snapshot(root, slug, url)
            out = parse(raw)
            (root / slug / "parsed.json").write_text(
                json.dumps(out, ensure_ascii=False)
            )
            return slug, {"day": out["published_day"], "turns": len(out["turns"])}
        except (OSError, ValueError, IncompleteRead) as exc:
            return slug, {"error": str(exc)}

    jobs = [
        (s, y, q)
        for sector in CHAINS.values()
        for s in sector
        for y, q in (
            [(y, q) for y in (2025, 2026) for q in range(1, 5)]
            + [(2024, 4), (2027, 1), (2027, 2)]
        )
    ]
    with ThreadPoolExecutor(3) as ex:
        data = dict(ex.map(one, jobs))
    (root / "coverage.json").write_text(json.dumps(data, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    collect(p.parse_args().root)
