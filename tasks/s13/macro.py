"""Point-in-time macro source staging: dated Federal Reserve publications."""

import argparse, json, re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta
from http.client import IncompleteRead
from pathlib import Path
from bs4 import BeautifulSoup
from .sources import snapshot, ET


def collect(root):
    urls = set()
    for yr in (2025, 2026):
        for kind, slug in [
            ("pressreleases", "press"),
            ("speech", "speeches"),
            ("testimony", "testimony"),
        ]:
            landing = (
                f"https://www.federalreserve.gov/newsevents/{kind}/{yr}-{slug}.htm"
            )
            try:
                soup = BeautifulSoup(
                    snapshot(root, "index/" + str(yr) + slug, landing), "lxml"
                )
            except (OSError, ValueError, IncompleteRead):
                continue
            for a in soup.select("a[href]"):
                h = a["href"]
                if re.fullmatch(
                    r"/newsevents/(?:speech|testimony|pressreleases)/[a-z]+"
                    + str(yr)
                    + r"\d{4}[a-z]?\.htm",
                    h,
                ):
                    urls.add("https://www.federalreserve.gov" + h)
    calendar = BeautifulSoup(
        snapshot(
            root,
            "index/calendar",
            "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm",
        ),
        "lxml",
    )
    for a in calendar.select("a[href]"):
        h = a["href"]
        if re.fullmatch(r"/monetarypolicy/fomcminutes202[56]\d{4}.htm", h):
            urls.add("https://www.federalreserve.gov" + h)

    def one(url):
        key = url.split("/")[-1]
        try:
            soup = BeautifulSoup(snapshot(root, "articles/" + key, url), "lxml")
            panel = soup.select_one("#article") or soup.select_one(".col__main")
            if not panel:
                raise ValueError("No main article")
            # Minutes are indexed by meeting date. The release timestamp must be
            # sourced from the announcement, never inferred from the URL.
            if "fomcminutes" in key:
                raise ValueError("Needs separate minutes publication timestamp")
            stamp = soup.select_one(".article__time")
            if not stamp:
                raise ValueError("Missing publication date")
            match = re.search(
                r"[A-Z][a-z]+ \d{1,2}, 20\d\d", stamp.get_text(" ", strip=True)
            )
            if not match:
                raise ValueError("No publication day")
            dt = datetime.strptime(match[0], "%B %d, %Y").date()
            asof = int(datetime.combine(dt + timedelta(days=1), time(), ET).timestamp())
            header = panel.select_one("h1,h2,h3")
            title = (
                header.get_text(" ", strip=True)
                if header
                else soup.title.get_text(" ", strip=True)
            )
            paragraphs = [
                " ".join(q.stripped_strings)
                for q in panel.select("p")
                if not q.find_parent(["footer", "nav"])
            ]
            text = "\n".join(q for q in paragraphs if len(q) > 30)
            if len(text) < 150:
                raise ValueError("No substantive body")
            r = dict(
                title=title,
                body=text,
                published_day=str(dt),
                available_utc=asof,
                url=url,
            )
            (root / "articles" / key / "article.json").write_text(json.dumps(r))
            return (key, asof)
        except (OSError, ValueError, IncompleteRead) as e:
            return key, str(e)

    with ThreadPoolExecutor(3) as ex:
        r = dict(ex.map(one, sorted(urls)))
    (root / "coverage.json").write_text(json.dumps(r, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    collect(p.parse_args().root)
