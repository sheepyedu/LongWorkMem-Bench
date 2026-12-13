import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from host.issued_packet import prepare, validate_packet
from host.release import file_sha


class HandoffCustody(unittest.TestCase):
    def test_only_the_receipted_appendix_may_differ(self):
        with TemporaryDirectory() as temp:
            root=Path(temp)
            base=root/"material/inbox/r2"
            base.mkdir(parents=True)
            (base/"desk-1.md").write_text("Original clearing report.\n")
            (base/"rider.eml").write_text("Filed customer authority.")
            (base/"work-order.md").write_text("Carry the open positions.")
            prev=root/"releases/r1"
            prev.mkdir(parents=True)
            (prev/"receipt.json").write_text(json.dumps({"deployment_sha":"deployment-x","image":"original"}))
            observation={"traffic":{"submitted":1,"request_sequences_completed":1,"requests_with_errors":0,
                                    "signed_vouchers":1,"p50_ms":1,"p99_ms":2},
                         "news":[{"from":"Cash desk","subject":"Original received","body":"Receipt 71 retained."}]}
            with patch("host.issued_packet.stage_preview",return_value=observation):
                folder=prepare(root,root/"material",1,object())
            issued=folder.parent
            receipt=json.loads((issued/"receipt.json").read_bytes())
            self.assertEqual(validate_packet(base,issued,2,"deployment-x"),receipt["packet_sha"])
            with self.assertRaises(ValueError):validate_packet(base,issued,2,"another-deployment")
            (folder/"rider.eml").write_text("Different commercial authority")
            with self.assertRaisesRegex(ValueError,"outside the handoff"):prepare(root,root/"material",1,object())
            (folder/"rider.eml").write_bytes((base/"rider.eml").read_bytes())
            annex=folder/"desk-1.md"
            annex.write_text("Substituted original\n## Production handoff from shift 1\n")
            receipt["issued_annex_sha"]=file_sha(annex)
            (issued/"receipt.json").write_text(json.dumps(receipt))
            with self.assertRaisesRegex(ValueError,"does not extend"):validate_packet(base,issued,2,"deployment-x")
