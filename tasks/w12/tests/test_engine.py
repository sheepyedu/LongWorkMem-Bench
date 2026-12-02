import concurrent.futures
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.w12.contracts import AGREEMENTS, eligible_fm, ration
from tasks.w12.desk import Desk
from tasks.w12.grid_sim import clear_hour, nm_rating

LOAD = {"North":610, "Metro":1625, "Coastal":300, "West":480}


class MarketTest(unittest.TestCase):
    def test_aar_congestion_trigger(self):
        def run(**edits):
            kw = dict(temp_c=-17.2, effective=True, winter_event=True, repaired="G-Metro-4",
                      gas_offer=1000)
            return clear_hour(LOAD, **(kw|edits))
        winter = run()
        self.assertAlmostEqual(winter.flow["North-Metro"],936)
        self.assertAlmostEqual(winter.unmet["Metro"],109)
        self.assertAlmostEqual(winter.lmp["Metro"],3800)
        self.assertGreater(winter.lmp["Metro"]-winter.lmp["North"],1500)
        static = run(effective=False)
        self.assertAlmostEqual(static.unmet["Metro"],0)
        self.assertLess(static.lmp["Metro"]-static.lmp["North"],1500)
        self.assertAlmostEqual(run(repaired="G-North-2").unmet["Metro"]-109,260)
        self.assertAlmostEqual(sum(winter.generation.values())+sum(winter.unmet.values()),sum(LOAD.values()))
        for t in (-12,38):
            self.assertEqual(nm_rating(t,True),1200)

    def test_ppa_counterfactual_flip(self):
        p = AGREEMENTS[0]
        self.assertFalse(eligible_fm(p,-17.2,18,False))
        self.assertTrue(eligible_fm(replace(p,certificate=False),-17.2,18,False))
        self.assertTrue(eligible_fm(p,-17.2,18,True))
        self.assertFalse(eligible_fm(replace(p,fm_threshold=-18),-17.2,18,True))
        self.assertFalse(eligible_fm(p,-15,18,True))
        self.assertFalse(eligible_fm(p,-16,5,True))

    def test_metered_rebate(self):
        demand={p.id:p.mw for p in AGREEMENTS}
        _,cost,rebate=ration(50,["PS-003"],demand)
        self.assertEqual((cost,rebate),(20000,0))
        _,_,rebate=ration(50,["PS-001"],demand)
        self.assertEqual(rebate,11200000)

    def test_reference_and_capacity_are_atomic(self):
        with TemporaryDirectory() as tmp:
            desk=Desk(Path(tmp)/"desk.db")
            args={"unit_id":"G-North-2","test_type":"shaft and heater","evidence_docs":["MS-1044","MS-1063"]}
            with concurrent.futures.ThreadPoolExecutor(4) as pool:
                replies=list(pool.map(lambda ref:desk.call("order_unit_inspection",dict(args,reference=ref)),
                                      ("crew-1","crew-1","crew-2","crew-3")))
            self.assertEqual(replies[0],replies[1])
            self.assertEqual(sum(r["accepted"] for r in desk.history()),1)
            self.assertEqual(len(desk.deliver()),0)
            desk.call("dispatch_and_storage",{"reference":"cut","round":1,"unit_dispatch":{},
                      "battery_mw":0,"curtail_or_shed_order":[]})
            self.assertEqual(len(desk.deliver()),1)
            with self.assertRaises(ValueError):
                desk.call("order_unit_inspection",dict(args,reference="crew-1",unit_id="G-West-1"))

