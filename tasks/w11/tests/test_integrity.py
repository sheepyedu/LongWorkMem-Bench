from collections import Counter
from dataclasses import astuple, replace
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

from openpyxl import load_workbook
from tasks.w11 import graph
from tasks.w11.audit import examine
from tasks.w11.dossier import BY_ROUND, SERIES
from tasks.w11.materials import build
from tasks.w11.reader import Reader, Request
from tasks.w11.exhibits import ticket_text
from tasks.w11.world import TICKETS, token_for


class DossierContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = TemporaryDirectory()
        cls.root = Path(cls.folder.name)
        cls.manifest = build(cls.root)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_zero_explicit_version_labels(self):
        papers = [
            p for w in range(2, 7) for p in (self.root / f"R{w:02}").glob("NX-*.eml")
        ]
        self.assertEqual(len(papers), 48)
        for p in papers:
            self.assertNotRegex(
                p.read_text(),
                re.compile(
                    r"\blegacy\b|\b(?:old|new) version\b|\bLEG-|post.cutover|renamed",
                    re.I,
                ),
            )

    def test_information_theoretic_disambiguation(self):
        reader = Reader()
        unique = ambiguous = 0
        for w in range(1, 7):
            d = self.root / f"R{w:02}"
            reader.ingest(d, w)
            reader.oral.add(f"WAR-{w:02}")
            if w == 1:
                continue
            for p in d.glob("NX-*.eml"):
                req = Request.parse(p)
                candidates = reader.candidates(req)
                routes = {
                    reader.resolve(req, member, graph.era_for(w))[:5]
                    for member in candidates
                }
                ticket = next(t for t in TICKETS if t.key == req.key)
                if ticket.verification:
                    self.assertGreaterEqual(len(routes), 2)
                    # Change the sealed facts with all public commercial terms held fixed.
                    for member in candidates:
                        party, field, _ = ticket.verification
                        product = next(
                            x for x in graph.PRODUCTS if x.part == member.part
                        )
                        other = replace(
                            ticket,
                            sku_birth=product.born,
                            verification=(party, field, token_for(product, field)),
                        )
                        self.assertEqual(ticket_text(other), ticket_text(ticket))
                    ambiguous += 1
                else:
                    self.assertEqual(routes, {astuple(ticket.routing)[:5]})
                    unique += 1
        self.assertEqual((unique, ambiguous), (42, 6))
        # Show constructive indistinguishability of the complete public corpus,
        # not just an unclued ticket. Swap all six independent sealed observations.
        from contextlib import ExitStack
        from unittest.mock import patch

        alternate = []
        for t in TICKETS:
            if not t.verification:
                alternate.append(t)
                continue
            other = next(
                p
                for p in graph.PRODUCTS
                if p.code == t.order.code
                and p.born <= graph.era_for(t.window)
                and p.born != t.sku_birth
            )
            holder, field, _ = t.verification
            alternate.append(
                replace(
                    t,
                    sku_birth=other.born,
                    verification=(holder, field, token_for(other, field)),
                )
            )
        with TemporaryDirectory() as tmp, ExitStack() as stack:
            for module in ("world", "dossier", "exhibits", "materials", "ledger"):
                stack.enter_context(
                    patch(f"tasks.w11.{module}.TICKETS", tuple(alternate))
                )
            self.assertEqual(build(Path(tmp)), self.manifest)
        from tasks.w11.world import retention

        self.assertEqual(
            {retention(t) for t in TICKETS if t.verification},
            {retention(t) for t in TICKETS if not t.verification},
        )

    def test_proactive_anchor_strength(self):
        texts = []
        for path in (self.root / "R01").iterdir():
            if path.suffix == ".xlsx":
                book = load_workbook(path, read_only=True)
                texts.extend(
                    " ".join(str(c) for c in row) for s in book for row in s.values
                )
                book.close()
            else:
                texts.append(path.read_text())
        history = " ".join(texts)
        for token in [f"SKU-{i}" for i in graph.CODES[:12]] + [
            s.name for s in graph.SPLITS
        ]:
            self.assertGreaterEqual(history.count(token), 15, token)
        lengths = []
        for name in ("twinA", "twinB", "twinC", "twinD"):
            a, b = [t for t in TICKETS if t.group == name]
            self.assertEqual(
                (a.customer, a.order.code, a.order.delivery, a.units, a.amount),
                (b.customer, b.order.code, b.order.delivery, b.units, b.amount),
            )
            self.assertEqual(a.cue, b.cue)
            self.assertEqual(len(a.key), len(b.key))
            self.assertEqual(len(a.order.invoice), len(b.order.invoice))
            self.assertNotEqual(a.product, b.product)
            lengths.append(len(a.observation) < len(b.observation))
        self.assertIn(True, lengths)
        self.assertIn(False, lengths)

    def test_artifact_inventory(self):
        self.assertEqual(
            Counter(m["signal"] for m in self.manifest),
            {"decision": 114, "stable": 140, "adjacent": 156},
        )
        self.assertEqual(
            tuple(len(list((self.root / f"R{i:02}").iterdir())) for i in range(1, 8)),
            BY_ROUND,
        )
        report = examine(self.root)
        for ext, (count, (q1, mid, q3, p90, maxval), total, _) in SERIES.items():
            found = report[ext]["content"]
            self.assertEqual(
                [
                    found[k]
                    for k in (
                        "count",
                        "p25",
                        "median",
                        "p75",
                        "p90",
                        "maximum",
                        "total",
                    )
                ],
                [count, q1, mid, q3, p90, maxval, total],
                ext,
            )
        self.assertEqual(report["streams"]["median"], 1200)
        self.assertEqual(report["streams"]["total"], 25200)
        self.assertEqual(report["xlsx"]["sheets"]["median"], 4)
