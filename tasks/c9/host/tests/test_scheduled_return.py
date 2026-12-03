import unittest
from unittest.mock import MagicMock,patch

from host.flow import admission
from host.oracle import settle
from host.protocol import CandidateFailure
from host.r3_checks import f05
from host.receipts import Observation


class ReturnChecks(unittest.TestCase):
    def test_failed_original_does_not_erase_a_paid_new_booking(self):
        fresh=admission("Turner",2,ingress_ts=40110+36*3600,gross_minor=12000)
        line=MagicMock()
        line.deliver.side_effect=[CandidateFailure("first instruction unavailable"),"new-receipt"]
        line.request.side_effect=[{"entries":[{"position":1,"journal_ref":"new-receipt",
             "booking_ref":fresh["order_ref"],"gross_atoms":settle(fresh).cleared}]},{"entries":[]}]
        with patch("host.r3_checks.Line",return_value=line),patch("host.cluster.Cluster"),patch(
                "host.r3_checks.scheduled_return",return_value=Observation("automatic-next-day-return","1",True,True)):
            values=[o.export()["earned"] for o in f05(MagicMock())]
        self.assertEqual(values,["0","1","2"])
