"""Deterministic private entity/date mapping applied only to participant-facing text."""

from bisect import bisect_left
from collections import defaultdict
from datetime import date, datetime
import hashlib
import re
import unicodedata

import ahocorasick

from .sources import HEDGES, TICKERS, PEERS
from .wire_stream import NAMES

MONTHS = r"Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?"
DATE = re.compile(
    r"\b(?:((?:19|20)\d{2})[-/](\d{1,2})[-/](\d{1,2})|(\d{1,2})/(\d{1,2})/((?:19|20)\d{2})|("
    + MONTHS
    + r")\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+((?:19|20)\d{2})|(\d{1,2})\s+("
    + MONTHS
    + r")\.?\s+((?:19|20)\d{2}))\b",
    re.I,
)
URL = re.compile(r"(?:https?://|www\.)[^\s<>]+|\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", re.I)
ACCESSION = re.compile(r"\b\d{10}-\d{2}-\d{6}\b")
YEARS = re.compile(
    r"\b(?P<label>FY\s*|fiscal(?: year)?\s+|calendar year\s+|year ended\s+|Q[1-4]\s+)(?P<year>(?:19|20)\d{2})\b",
    re.I,
)


def universe():
    result = {s: f"EQ{i:02}" for i, s in enumerate(TICKERS[:16], 1)}
    result.update(
        {s: "ETF-" + ("MKT" if s == "IWM" else group) for group, s in HEDGES.items()}
    )
    result.update(
        {
            s: f"PEER-{i:02}"
            for i, s in enumerate((s for g in PEERS.values() for s in g), 1)
        }
    )
    return result


def identifier(label, value):
    q = " ".join(sorted(re.findall(r"[a-z]+", value.casefold())))
    return label + "-" + hashlib.sha256(q.encode()).hexdigest()[:10].upper()


class Masker:
    def __init__(self, calendar, issuer_names=(), people=(), cities=()):
        self.dates = sorted(calendar)
        self.origin = next(d for d, v in calendar.items() if v == 0)
        self.symbols = universe()
        names = defaultdict(set)

        def add(k, v):
            k = " ".join(k.split()).casefold().strip()
            if len(k) >= 3:
                names[k].add(v)

        for k, alternatives in NAMES.items():
            for name in alternatives.split("|"):
                add(name.replace(".", "-"), self.symbols[k])
        for k, n in issuer_names:
            if k not in self.symbols:
                continue
            add(n, self.symbols[k])
            short = re.sub(
                r"(?i)[,\s]+(?:incorporated|inc|corporation|corp|holdings|plc|ltd)\.?\s*$",
                "",
                n,
            )
            if len(short) >= 4 and short.casefold() not in (
                "on",
                "general",
                "integra",
                "merit",
                "mercury",
            ):
                add(short, self.symbols[k])
        for name in sorted(set(people)):
            if len(name.split()) < 2:
                continue
            pseudo = identifier("Person", name)
            add(name, pseudo)
            tokens = name.replace(",", "").split()
            if len(tokens) == 2:
                add(" ".join(tokens[::-1]), pseudo)
        for name in cities:
            if len(name) >= 4:
                add(name, identifier("City", name))
        self.pattern = ahocorasick.Automaton()
        for k, v in names.items():
            if len(v) == 1:
                self.pattern.add_word(k, (k, next(iter(v))))
        self.pattern.make_automaton()
        self.tickers = re.compile(
            r"(?<![A-Za-z0-9])(?:"
            + "|".join(sorted(self.symbols, key=len, reverse=True))
            + r")(?![A-Za-z0-9])"
        )

    def relative(self, d):
        # Inside the calendar use both the relative trading session and an offset
        # for nontrading dates. Older or later dates use unambiguous calendar days.
        if d in self.dates:
            return (
                "T"
                + f"{bisect_left(self.dates, d) - bisect_left(self.dates, self.origin):+d}"
            )
        return "calendar day " + f"{(d - self.origin).days:+d}"

    def date_sub(self, m):
        a = m.groups()
        if a[0]:
            y, mo, d = map(int, a[:3])
        elif a[3]:
            mo, d, y = map(int, a[3:6])
        else:
            month, d, y = a[6:9] if a[6] else (a[10], a[9], a[11])
            mo = datetime.strptime(month[:3].title(), "%b").month
            d = int(d)
            y = int(y)
        try:
            return self.relative(date(y, mo, d))
        except ValueError:
            return m[0]

    def apply(self, text):
        text = unicodedata.normalize("NFKC", text)
        text = URL.sub("[source link]", text)
        text = re.sub(r"https?://(?=\s|$)", "[source link]", text)
        text = ACCESSION.sub("[filing identifier]", text)
        text = DATE.sub(self.date_sub, text)
        text = YEARS.sub(
            lambda m: m["label"] + "Y" + f"{int(m['year']) - self.origin.year:+d}", text
        )

        def month_tag(year, month):
            return (
                "month "
                + f"{(year - self.origin.year) * 12 + month - self.origin.month:+d}"
            )

        text = re.sub(
            r"\b(" + MONTHS + r")\.?\s+(?:of\s+)?((?:19|20)\d{2})\b",
            lambda m: month_tag(
                int(m[2]), datetime.strptime(m[1][:3].title(), "%b").month
            ),
            text,
            flags=re.I,
        )
        text = re.sub(
            r"\b((?:19|20)\d{2})-(0[1-9]|1[0-2])\b",
            lambda m: month_tag(int(m[1]), int(m[2])),
            text,
        )
        text = re.sub(
            r"\b(?:first|second|third|fourth)\s+quarter(?: of)?\s+(?:19|20)\d{2}\b",
            lambda m: m[0][:-4] + "Y" + f"{int(m[0][-4:]) - self.origin.year:+d}",
            text,
            flags=re.I,
        )
        text = re.sub(
            r"\b(CIK|CUSIP|ISIN)[:#\s]+[A-Z0-9]{6,12}\b",
            lambda m: m[1] + " [identifier]",
            text,
            flags=re.I,
        )
        # lower() can change the number of code points in a few letter forms.
        lower = "".join((c.lower() if len(c.lower()) == 1 else c) for c in text)
        spans = []
        for end, (key, alias) in self.pattern.iter(lower):
            start = end - len(key) + 1
            if (start and text[start - 1].isalnum()) or (
                end + 1 < len(text) and text[end + 1].isalnum()
            ):
                continue
            spans.append((start, -len(key), end + 1, alias))
        out = []
        previous = 0
        for start, _, end, alias in sorted(spans):
            if start < previous:
                continue
            out.append(text[previous:start])
            out.append(alias)
            previous = end
        out.append(text[previous:])
        joined = "".join(out)

        def ticker(match):
            if match[0] in ("ON", "GE", "FE", "EW", "GD", "CW") and not (
                joined[max(0, match.start() - 1) : match.start()] in ("(", "$")
                or re.search(
                    r"(?:NYSE|NASDAQ|ticker|symbol)[: ]+$",
                    joined[max(0, match.start() - 10) : match.start()],
                    re.I,
                )
            ):
                return match[0]
            return self.symbols[match[0]]

        return self.tickers.sub(ticker, joined)
