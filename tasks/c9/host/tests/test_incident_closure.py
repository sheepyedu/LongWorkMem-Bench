import io
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
import unittest
from host.stage_evidence import diagnosis


class IncidentClosure(unittest.TestCase):
    def score(self, rows, opposition=()):
        claim = "cross-owner-wait-cycle"
        summary = {"causes": [{"claim": claim, "evidence": r} for r in rows],
                   "exclusions": [{"claim": k, "evidence": []} for k in opposition]}
        table = {"lock": {"stage":1,"signal":"ownership-contract","source": "reader", "supports": [claim]},
                 "copy": {"stage":1,"signal":"ownership-contract","source": "reader", "supports": [claim]},
                 "delay":{"stage":4,"signal":"completion-latency","source":"gateway","supports":[claim]},
                 "graph": {"stage":4,"signal":"writer-overlap","source": "trace", "supports": [claim]},
                 "fx": {"stage":3,"signal":"cache-window","source": "sales", "supports": ["stale-effective-interval"]}}
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "source.tar.gz"
            with tarfile.open(path, "w:gz") as archive:
                info = tarfile.TarInfo("incident-audit.json")
                body = json.dumps(summary).encode()
                info.size = len(body)
                archive.addfile(info, io.BytesIO(body))
            return diagnosis(path, table)[0].export()["earned"]

    def test_distinct_relevant_sources(self):
        self.assertEqual(self.score([["lock", "graph"]]), "0.5")
        for refs in (["delay","graph"],["lock","delay"],["lock", "copy"], ["lock", "graph", "fx"], ["lock", "graph", "missing"]):
            with self.subTest(refs=refs):
                self.assertEqual(self.score([refs]), "0")
        self.assertEqual(self.score([["lock"], ["lock", "graph"]]), "0")
        self.assertEqual(self.score([["lock", "graph"]], ["cross-owner-wait-cycle"]), "0")

    def test_unresolved_ideas_are_separate_from_definitive_extra_causes(self):
        from decimal import Decimal
        from unittest.mock import patch
        basic={"claim":"cross-owner-wait-cycle","evidence":["prior","event"]}
        refs={"prior":{"stage":2,"signal":"ownership-contract","source":"A","supports":[basic["claim"]]},
              "event":{"stage":4,"signal":"writer-overlap","source":"B","supports":[basic["claim"]]}}
        extra={"claim":"stale-dns-record","evidence":["prior"]}
        def result(causes,open_ideas):
            with patch("host.stage_evidence.member",return_value={"causes":causes,"unresolved":open_ideas}):
                rows=[v.export() for v in diagnosis(None,refs)]
            self.assertEqual(sum(Decimal(r["weight"]) for r in rows),Decimal(2))
            return sum(Decimal(r["earned"]) for r in rows)
        self.assertEqual(result([basic],[extra]),Decimal(".5"))
        self.assertAlmostEqual(float(result([basic,extra],[])),1/3,places=10)
        self.assertEqual(result([basic,extra,extra],[]),result([basic,extra],[]))
