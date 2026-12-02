"""Sample open Common Crawl news captures with original URLs, dates and content digests."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
import gzip, json, re
from http.client import IncompleteRead
from pathlib import Path
from urllib.request import Request, urlopen
from bs4 import BeautifulSoup

PUBLISHERS = {
    "com,fool)": "finance",
    "com,nasdaq)": "finance",
    "com,businesswire)": "wire",
    "com,globenewswire)": "wire",
    "com,prnewswire)": "wire",
    "com,semiengineering)": "chips",
    "com,semiconductor-digest)": "chips",
    "com,electronicsweekly)": "chips",
    "com,eenewseurope)": "chips",
    "com,utilitydive)": "power",
    "com,tdworld)": "power",
    "com,power-eng)": "power",
    "com,powermag)": "power",
    "com,defensenews)": "defense",
    "com,breakingdefense)": "defense",
    "com,militaryaerospace)": "defense",
    "com,massdevice)": "devices",
    "com,medtechdive)": "devices",
    "com,medicaldesignandoutsourcing)": "devices",
}
KEYWORDS = re.compile(
    r"cohu|aehr|optoelectronic|semiconduct|wafer|chipmaker|chip-manufactur|chip-test|photonics|optical-transceiv|argan|vicor|belden|power-grid|electric-grid|transformer|substation|power-suppl|mercury-systems|napco|nlight|photronic|defense-electronic|avionic|aerospace-electronic|merit-medical|atricure|orthofix|integra-life|medtech|medical-device|cardiac-device|surgical-device|surgical-robot",
    re.I,
)
BAD = re.compile(
    r"/tag/|/author/|/category/|/page/\d+|/video/|/podcasts?/|\.pdf$|[?&]page=|/wp-content/|/events?/|/sitemap",
    re.I,
)


def block_list(root, idx):
    dest = root / (idx + ".blocks")
    if dest.is_file():
        return json.loads(dest.read_text())
    base = "https://data.commoncrawl.org/cc-index/collections/" + idx + "/indexes/"
    selected = {}
    prev = None
    with urlopen(base + "cluster.idx", timeout=90) as stream:
        for line in stream:
            fields = line.decode().rstrip().split("\t")
            key = fields[0].split(")", 1)[0] + ")"
            if key in PUBLISHERS or (
                prev and prev[0].split(")", 1)[0] + ")" in PUBLISHERS
            ):
                for r in (prev, fields):
                    if r:
                        selected[(r[1], r[2])] = r[1:4]
            prev = fields
    data = list(selected.values())
    dest.write_text(json.dumps(data))
    return data


def chunk(url, off, size):
    # Use the public range-addressed archival object, never a live publisher login.
    req = Request(url, headers={"Range": f"bytes={off}-{off + size - 1}"})
    with urlopen(req, timeout=55) as resp:
        if resp.status != 206 or not resp.headers.get("Content-Range", "").startswith(
            f"bytes {off}-{off + size - 1}/"
        ):
            raise ValueError("Wrong archival range")
        buf = resp.read(size + 1)
    if len(buf) != size:
        raise ValueError("Incomplete archival range")
    return gzip.decompress(buf)


def index(root, idx):
    base = "https://data.commoncrawl.org/cc-index/collections/" + idx + "/indexes/"
    result = {}
    errors = []

    def scan(row):
        name, off, size = row
        out = []
        for line in chunk(base + name, int(off), int(size)).splitlines():
            raw, ts, body = line.split(b" ", 2)
            group = PUBLISHERS.get(raw.decode(errors="replace").split(")", 1)[0] + ")")
            if not group:
                continue
            rec = json.loads(body)
            url = rec["url"]
            if (
                rec.get("status") != "200"
                or rec.get("mime") != "text/html"
                or BAD.search(url)
            ):
                continue
            if group in ("wire", "finance") and not KEYWORDS.search(url):
                continue
            if rec.get("languages", "eng") not in ("eng", None):
                continue
            if not 2000 < int(rec["length"]) < 3500000:
                continue
            rec.update(group=group, capture=ts.decode())
            out.append(rec)
        return out

    blocks = block_list(root, idx)
    with ThreadPoolExecutor(4) as pool:
        futures = [(r, pool.submit(scan, r)) for r in blocks]
        for row, f in futures:
            try:
                for rec in f.result():
                    key = rec["url"].split("?")[0].rstrip("/")
                    if key not in result or rec["capture"] < result[key]["capture"]:
                        result[key] = rec
            except (OSError, ValueError, IncompleteRead) as exc:
                errors.append([row, str(exc)])
    (root / (idx + ".jsonl")).write_text(
        "".join(json.dumps(x) + "\n" for x in result.values())
    )
    (root / (idx + ".errors.json")).write_text(json.dumps(errors))
    return len(blocks), len(result), len(errors)


def article(rec):
    payload = chunk(
        "https://data.commoncrawl.org/" + rec["filename"],
        int(rec["offset"]),
        int(rec["length"]),
    )
    warc, http, html = payload.split(b"\r\n\r\n", 2)
    if b"WARC-Type: response" not in warc or not http.startswith(b"HTTP/"):
        raise ValueError("Not a page capture")
    if html.startswith(b"\x1f\x8b"):
        html = gzip.decompress(html)
    soup = BeautifulSoup(html, "lxml")
    stamp = soup.select_one(
        'meta[property="article:published_time"],meta[name="datePublished"],meta[itemprop="datePublished"],time[datetime]'
    )
    published = (stamp.get("content") or stamp.get("datetime")) if stamp else None
    node = soup.select_one(
        'article, [itemprop="articleBody"], .release-body, .article-body, .article__body, .bw-release-story, .wp-block-post-content, .entry-content, .story-body, .article__content'
    )
    title = soup.select_one("h1")
    if not published:
        for script in soup.select('script[type="application/ld+json"]'):
            try:
                obj = json.loads(script.string or "")
            except ValueError:
                continue
            stack = [obj]
            while stack:
                item = stack.pop()
                if isinstance(item, list):
                    stack.extend(item)
                    continue
                if not isinstance(item, dict):
                    continue
                if (
                    item.get("datePublished")
                    and "article" in str(item.get("@type", "")).lower()
                ):
                    published = item["datePublished"]
                    break
                if "@graph" in item:
                    stack.append(item["@graph"])
            if published:
                break
    if not node or not title or not published:
        raise ValueError("Missing article, heading or publication date")
    released = datetime.fromisoformat(published.replace("Z", "+00:00"))
    if released.tzinfo is None:
        raise ValueError("Unzoned publication")
    seen = datetime.strptime(rec["capture"], "%Y%m%d%H%M%S").replace(
        tzinfo=timezone.utc
    )
    if seen < released or seen - released > timedelta(days=30):
        raise ValueError("Stale or premature capture")
    paras = [" ".join(p.stripped_strings) for p in node.find_all("p")]
    text = "\n".join(x for x in paras if len(x) > 45)
    if len(text) < 400:
        raise ValueError("Insufficient article text")
    return {
        "url": rec["url"],
        "published_utc": int(released.timestamp()),
        "available_utc": int(seen.timestamp()),
        "title": title.get_text(" ", strip=True),
        "body": text,
        "warc_digest": rec["digest"],
        "group": rec["group"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("indices", nargs="+")
    args = parser.parse_args()
    args.root.mkdir(exist_ok=True, parents=True)
    for idx in args.indices:
        print(idx, index(args.root, idx), flush=True)
