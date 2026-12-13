import unittest
from tasks.c11.orbitcraft.host.profile import family, dispatch_rows, table
from tasks.c11.orbitcraft.author.probes import base
from tasks.c11.orbitcraft.public.starter.wire import Dispatch


class PublicDiagnostics(unittest.TestCase):
    def test_equivalent_whitespace_has_identical_diagnostic(self):
        a = b"PLAN2 2\n0 0\n1 1 0 20\n"
        b = b"  PLAN2 2\t0 0 1\n1   0 20 "
        self.assertEqual(dispatch_rows(a), dispatch_rows(b))
        x = base()
        m = Dispatch(
            x.horizon,
            x.stage,
            x.incident,
            x.sat,
            x.station,
            x.job,
            x.arcs,
            x.solar,
            x.closures,
            x.locked,
            x.incumbent,
            x.cloudy,
        )
        self.assertEqual(table(m, a), table(m, b))
        self.assertEqual(sum(sum(v[3:6]) for shell in table(m, b) for v in shell), 2)

    def test_qualification_and_dish_capacity_have_separate_causes(self):
        self.assertEqual(family("qualification_reservation"), "vehicle_availability")
        self.assertEqual(family("station_maintenance"), "site_availability")
        self.assertEqual(family("antenna_reacquisition"), "antennas")
