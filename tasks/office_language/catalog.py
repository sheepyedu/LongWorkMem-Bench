"""Localize office material while preserving business keys and dated identifiers."""

from functools import lru_cache
import json
from pathlib import Path
import re

HAN = re.compile(r"[\u3400-\u9fff]+")
BREAK = re.compile(r"([。！？；\r\n]+)")
PARAM = re.compile(r"\{(\d+)\}")
FOLDER = Path(__file__).parent


class Catalog:
    def __init__(self, task):
        self.terms = json.loads((FOLDER / (task + "-terms.json")).read_text())
        path = FOLDER / (task + "-sentences.json")
        self.sentences = json.loads(path.read_text()) if path.exists() else {}
        overrides = FOLDER / (task + "-paragraphs.json")
        self.paragraphs = (
            json.loads(overrides.read_text()) if overrides.exists() else {}
        )
        # Verbatim W1 routing suffixes are published in prose, not as source columns.
        self.controls = dict(self.terms)
        if task == "w1":
            self.controls.update({"补发待批": "resend pending approval", "重拟待批": "redraft pending approval"})
        self.inverse = {en: zh for zh, en in self.controls.items()}
        if len(self.inverse) != len(self.controls):
            raise ValueError("Ambiguous business vocabulary")
        ordered = sorted(self.terms, key=len, reverse=True)
        self.forward = re.compile("|".join(map(re.escape, sorted(self.controls, key=len, reverse=True))))
        self.backward = re.compile(
            "|".join(map(re.escape, sorted(self.inverse, key=len, reverse=True)))
        )
        # Long names are also used verbatim in prose (including references to other files).
        self.tokens = re.compile(
            "|".join(re.escape(k) for k in ordered if len(k) > 1)
            + r"|[A-Za-z0-9]+(?:[._@/-][A-Za-z0-9]+)*"
        )

    def symbol(self, text, inverse=False):
        if inverse:
            # A Chinese field name typed into an English form is not the published key.
            # Escape original ideographs before decoding legitimate English identifiers.
            text = HAN.sub(lambda m: "".join(f"~U{ord(c):X}~" for c in m[0]), text)
            return self.backward.sub(lambda m: self.inverse[m[0]], text)
        translated = self.forward.sub(lambda m: self.controls[m[0]], text)
        if HAN.search(translated):
            raise ValueError(f"Uncatalogued public identifier: {text}")
        return translated

    def pattern(self, text):
        values = []

        def token(m):
            values.append(self.terms.get(m[0], m[0]))
            return "{" + str(len(values) - 1) + "}"

        return self.tokens.sub(token, text), values

    def sentence(self, text):
        if not HAN.search(text):
            return text
        lead = text[: len(text) - len(text.lstrip())]
        tail = text[len(text.rstrip()) :]
        src = text.strip()
        if src in self.terms:
            return lead + self.terms[src] + tail
        key, params = self.pattern(src)
        if key not in self.sentences:
            raise ValueError(f"Missing English sentence: {src} ({key})")
        return (
            lead
            + PARAM.sub(lambda m: params[int(m[1])], self.sentences[key]).rstrip(".")
            + tail
        )

    def text(self, text):
        if not HAN.search(text):
            return text
        if "\n" in text or "\r" in text:
            return "".join(
                self.text(line) if idx % 2 == 0 else line
                for idx, line in enumerate(re.split(r"(\r\n|\n|\r)", text))
            )
        if text.strip() in self.paragraphs:
            return self.paragraphs[text.strip()]
        return "".join(
            self.sentence(part)
            if i % 2 == 0
            else part.translate(
                str.maketrans({"。": ". ", "！": "! ", "？": "? ", "；": "; "})
            )
            for i, part in enumerate(BREAK.split(text))
        )


@lru_cache(maxsize=2)
def catalog(task):
    return Catalog(task)
