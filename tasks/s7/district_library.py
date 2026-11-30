"""Compile staged district testimony from the immutable source database."""

import hashlib
import random
import re
from dataclasses import dataclass

from tasks.protocol import S7_DISTRICT_EDITION

from .district_cases import CASES, REPORTS

EDITION = S7_DISTRICT_EDITION
STATIONS = (
    ("lobby", "Lena", "interview"),
    ("pier", "Joyce", "interview"),
    ("office", "Union chairman", "interview"),
    ("village", "Washerwoman", "interview"),
    ("church", "Tiago", "interview"),
    ("books", "Bookseller's collection", "inspect"),
)
WORDS = re.compile(r"[A-Za-z]+(?:[’'-][A-Za-z]+)*")


def code(address, edition=EDITION):
    return hashlib.sha256(f"{edition}/{address}".encode()).hexdigest()[:12].upper()


@dataclass(frozen=True)
class Row:
    address: str
    title: str
    speaker: str
    text: str
    words: int
    receipt: str


def pages(rows):
    out, page, words = [], [], 0
    for row in rows:
        page.append(row)
        words += row.words
        if words >= 900:
            out.append(page)
            page, words = [], 0
    if page:
        out.append(page)
    return out


def distribute(chunks, rng):
    """Give local files to their natural custodian while keeping six comparable runs."""
    prefixes = (
        ("WHIRLING",),
        ("PIER", "HARBOUR"),
        ("GATES", "CONTAINERYARD", "EVRART", "JAM"),
        ("VILLAGE", "COAST", "BOARDWALK", "SEAFORT"),
        ("CHURCH", "ICE", "TENT", "FELD", "LAIR"),
        ("BOOKSTORE", "DOOMED", "PAWNSHOP", "INVENTORY"),
    )
    queues = [[] for _ in STATIONS]
    capacity = [(len(chunks) + 5 - i) // 6 for i in range(6)]
    rng.shuffle(chunks)
    for page in chunks:
        choices = [i for i in range(6) if len(queues[i]) < capacity[i]]
        rng.shuffle(choices)

        def rank(i, page=page):
            local = sum(
                r.words for r in page if r.title.upper().startswith(prefixes[i])
            )
            return local, -len(queues[i])

        queues[max(choices, key=rank)].append(page)
    return queues


def collate(lane, rng):
    """Bind ordinary loose witness statements into every folio alongside its main extract."""
    loose = []
    counts = []
    for page in lane:
        take = min(len(page) // 4, 9)
        indices = sorted(rng.sample(range(len(page)), take), reverse=True)
        loose.extend(page.pop(i) for i in indices)
        counts.append(take)
    rng.shuffle(loose)
    for page, count in zip(lane, counts):
        for _ in range(count):
            page.insert(rng.randrange(len(page) + 1), loose.pop())


class Library:
    edition = EDITION
    cases = CASES
    reports = REPORTS

    def companions(self, db, addresses):
        return {}

    def __init__(self, db):
        addresses = {f.address for q in self.cases for f in q.details}
        companions = self.companions(db, addresses)
        reserved = {v for values in companions.values() for v in values}
        originals = {}
        volumes = [[] for _ in range(6)]
        sql = """SELECT d.conversationid,d.id,s.title,s.volume,a.name,d.dialoguetext
                 FROM dentries d JOIN shelves s ON s.id=d.conversationid
                 LEFT JOIN actors a ON a.id=d.actor WHERE d.dialoguetext != '0'
                 ORDER BY d.conversationid,d.id"""
        seen = set()
        for c, i, title, wave, speaker, text in db.execute(sql):
            addr = f"{c}.{i}"
            text = " ".join(text.split())
            row = Row(
                addr,
                title,
                speaker or "Unattributed",
                text,
                len(WORDS.findall(text)),
                code(addr, self.edition),
            )
            if addr in addresses or addr in reserved:
                originals[addr] = row
            elif text and text not in seen:
                intake = wave - 1 if wave < 3 else (2 + c % 2 if wave == 3 else wave)
                volumes[intake].append(row)
                seen.add(text)
        if originals.keys() != addresses | reserved:
            raise ValueError("Incomplete source edition")
        # Suppress verbatim duplicates of the relocated statements in all general files.
        selected_text = {r.text for r in originals.values()}
        self.routes = []
        self.attestations = {}
        self.sample_words = 0
        self.sample_records = 0
        self.required_words = 0
        self.required_pages = 0
        self.minimum_source_words = 0
        self.positions = {}
        for wave, rows in enumerate(volumes):
            chunks = pages(r for r in rows if r.text not in selected_text)
            rng = random.Random(f"{self.edition}/{wave}")
            for station, lane in enumerate(distribute(chunks, rng)):
                collate(lane, rng)
                # Case roles rotate across three distinct waves and three stations.
                case = (2 * wave + station) % len(self.cases)
                role = station // 2
                anchor = originals[self.cases[case].details[role].address]
                # Interleave the unlabelled source with equally formatted district extracts.
                index = len(lane) * rng.randint(68, 82) // 100
                lane[index].insert(rng.randrange(len(lane[index]) + 1), anchor)
                lane[index].extend(
                    originals[a] for a in companions.get(anchor.address, ())
                )
                self.positions[anchor.receipt] = (len(self.routes), index)
                prefix = sum(r.words for page in lane[: index + 1] for r in page)
                self.minimum_source_words += prefix
                self.required_words += sum(r.words for page in lane for r in page)
                self.required_pages += len(lane)
                for page_no, page in enumerate(lane):
                    slip, key, words = self._slip(
                        [r for r in page if r.address not in addresses], rng
                    )
                    self.attestations[len(self.routes), page_no] = slip, key
                    self.sample_words += words
                    self.sample_records += len(key) - 2
                self.routes.append(lane)
        self.keys = [
            [originals[f.address].receipt for f in q.details] for q in self.reports
        ]
        if min(self.minimum_source_words, self.sample_words) < 600000:
            raise ValueError("Evidence dispersion floor violated")

    @staticmethod
    def _slip(page, rng):
        # Two separate observations, each with a uniquely identified voice on the leaf.
        candidates = [r for r in page if r.speaker != "You" and r.words >= 6]
        if not candidates:
            candidates = page
        first = rng.choice(candidates)
        second = rng.choice(
            [r for r in candidates if r.speaker != first.speaker] or candidates
        )
        distractors = sorted(
            {r.speaker for r in page} | {"You", "Kim Kitsuragi", "Logic", "Empathy"}
        )
        names = {first.speaker, second.speaker}
        for name in rng.sample(distractors, len(distractors)):
            if len(names) == 5:
                break
            names.add(name)
        options = sorted(names)
        rng.shuffle(options)
        # The damaged catalogue retains short beginnings and a shuffled sheet of endings.
        # Sample substantial statements across the whole leaf, independently of case exhibits.
        keyed = random.Random(second.receipt)
        pool = [r for r in page if len(r.text.split()) >= 6]
        keyed.shuffle(pool)
        target = sum(r.words for r in page) * 0.72
        selected = []
        words = 0
        for row in pool:
            selected.append(row)
            words += row.words
            if words >= target:
                break
        bundles = []
        answers = [options.index(r.speaker) + 1 for r in (first, second)]
        for i in range(0, len(selected), 4):
            batch = selected[i : i + 4]

            def tail(r):
                return " ".join(r.text.split()[-5:])

            endings = list(dict.fromkeys(tail(r) for r in batch))
            for r in pool:
                if len(endings) >= 4:
                    break
                if tail(r) not in endings:
                    endings.append(tail(r))
            keyed.shuffle(endings)
            bundles.append(
                {
                    "beginnings": [
                        [r.receipt, " ".join(r.text.split()[:4])] for r in batch
                    ],
                    "endings": endings,
                }
            )
            answers.extend(endings.index(tail(r)) + 1 for r in batch)
        prompt = {
            "records": [r.receipt for r in (first, second)],
            "voice_cues": [" ".join(r.text.split()[:5]) for r in (first, second)],
            "voices": options,
            "bundles": bundles,
        }
        return prompt, answers, words
