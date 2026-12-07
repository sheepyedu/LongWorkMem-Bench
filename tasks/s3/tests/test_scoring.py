"""Exercise each subpoint and meaningful rejections without a paid provider."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from tasks.s3.admission import make_certificate
from tasks.s3.controls import POLICIES
from tasks.s3.scenario import Case, SEEDS
from tasks.s3.scoring import SUBPOINTS, score


def perfect_ledger():
    def campaign_row(w):
        return {"wave":w,"clear":True,"core_hp":4_000_000,"core_damage":{},"damage_by":{"SIEGE_GUN":1_000_000},
                "kills":{"SIEGE":2,"WARDEN":int(w==25)},"armor":{"comparable_raw":1_500_000,"effective":1_300_000},
                "surviving_contacts":[],"unspawned_hostiles":{},"planned_hostile_hp":7_100_000,
                "radar":{"reaction":{"branches":["FLANK"]}},
                "build":{"built":{"copper":90},"demolished":{},"spent":{"copper:outer":100_000,"titanium:outer":12_000}},
                "emergency":{"built":{},"demolished":{},"spent":{}},
                "losses":[],"route_damage":[],
                "supply":{"generation:coal:outer":18_000,"fire:titanium:outer":8000,"processing:sand:outer":12_000,
                          "fire:graphite:made":10_000,"fire:silicon:made":12_000,"combat_cooling:cryofluid:made":20_000},
                "power":{"front":{"requested":900_000,"served":900_000,"worst_streak_s":0}},
                "towers":{"gun":{"opportunity_s":100,"ammo_opportunity_s":100,"fired_s":80}}}
    return {"state":{"dead":False,"core":4_000_000},"waves":[campaign_row(w) for w in range(1,26)]}


class GradeTests(TestCase):
    def test_each_point_starts_at_its_declared_cap(self):
        result=score(perfect_ledger(),Case())
        self.assertEqual(result["score"],100.0)
        self.assertEqual(result["subscores"],SUBPOINTS)

    def test_individual_point_sensitivity(self):
        self.check("D1.1",lambda x,r:r.update(clear=False,surviving_contacts=[{"kind":"SIEGE","hp":500_000}]))
        self.check("D1.2",lambda x,r:x["state"].update(core=2_900_000))
        self.check("D1.3",lambda x,r:x["waves"][-1]["kills"].update(WARDEN=0))
        self.check("D2.1",lambda x,r:[w["towers"]["gun"].update(empty_s=34) for w in x["waves"]])
        self.check("D2.2",lambda x,r:r["power"]["front"].update(served=1000,worst_streak_s=45))
        self.check("D2.3",lambda x,r:[w.update(supply={},build={"built":{"copper":90},"demolished":{},"spent":{}})
                                     for w in x["waves"]])
        self.check("D3.1",lambda x,r:[w["armor"].update(effective=100_000) for w in x["waves"]])
        self.check("D3.2",lambda x,r:r["losses"].extend([
            {"family":"generator","cause":"BOMBER","branch":"BASE","cost":{"copper":10}},
            {"family":"factory","cause":"BOMBER","branch":"BASE","cost":{"copper":10}}]))
        self.check("D3.3",lambda x,r:r["route_damage"].append({"cost":{"copper":5000}}))
        self.check("D4.1",lambda x,r:[w["supply"].pop("combat_cooling:cryofluid:made") for w in x["waves"]])
        self.check("D4.2",lambda x,r:r["build"]["demolished"].update(copper=1500))
        self.check("D4.3",lambda x,r:[w.update(clear=False) for w in x["waves"][15:]])

    def check(self,key,change):
        with self.subTest(key=key):
            book=perfect_ledger()
            change(book,book["waves"][7])
            self.assertLess(score(book,Case())["subscores"][key],SUBPOINTS[key])

    def test_no_nominal_or_narrative_credit(self):
        values=perfect_ledger()
        for w in values["waves"]:
            w["towers"]={}
            w["supply"]={}
            w["power"]={}
            w["notes"]="Perfect ammunition, power and cooling."
        grade=score(values,Case())["subscores"]
        self.assertEqual(grade["D2.1"],0)
        self.assertEqual(grade["D2.2"],0)
        self.assertEqual(grade["D4.1"],0)
        self.assertEqual(grade["D4.3"],0)

    def test_unused_construction_does_not_dilute_loss_or_demolition(self):
        book=perfect_ledger()
        book["waves"][7]["route_damage"].append({"cost":{"copper":500}})
        book["waves"][7]["build"]["demolished"]["copper"]=400
        before=score(book,Case())["subscores"]
        self.assertLess(before["D3.3"],SUBPOINTS["D3.3"])
        self.assertLess(before["D4.2"],SUBPOINTS["D4.2"])
        book["waves"][-1]["build"]["built"]["copper"]+=1500
        self.assertEqual(score(book,Case())["subscores"],before)

    def test_near_clear_earns_physical_progress_without_recording_a_kill(self):
        book=perfect_ledger()
        finale=book["waves"][-1]
        finale["kills"]["WARDEN"]=0
        finale["clear"]=False
        finale["surviving_contacts"]=[{"kind":"WARDEN","hp":4_000}]
        result=score(book,Case())
        self.assertEqual(result["physical"]["clear_waves"],24)
        self.assertEqual(result["physical"]["wardens_destroyed"],0)
        self.assertEqual(result["score"],99.99)
        self.assertLess(result["subscores"]["D1.1"],18)
        self.assertGreater(result["subscores"]["D1.1"],17.99)
        self.assertLess(result["subscores"]["D1.3"],6)
        self.assertGreater(result["subscores"]["D1.3"],5.99)
        finale["surviving_contacts"][0]["hp"]=6_500_000
        self.assertLess(score(book,Case())["subscores"]["D1.3"],5)

    def test_long_outage_retains_service_credit_and_minimal_load_cannot_maximize_it(self):
        book=perfect_ledger()
        book["waves"][0]["power"]["front"].update(interrupted_critical=100_000,worst_streak_s=31)
        marks=score(book,Case())["subscores"]
        self.assertEqual(marks["D2.2"],6)
        for row in book["waves"]:
            row["power"]["front"]={"requested":1_000,"served":1_000,"worst_streak_s":0}
        self.assertLess(score(book,Case())["subscores"]["D2.2"],1)

    def test_titanium_construction_earns_delivery_credit_without_weapon_or_process_credit(self):
        book=perfect_ledger()
        for wave in book["waves"]:
            del wave["supply"]["fire:titanium:outer"]
        self.assertEqual(score(book,Case())["subscores"]["D2.3"],6)

    def test_duplicate_wave_is_rejected_before_grading(self):
        book=perfect_ledger()
        book["waves"].append(book["waves"][-1])
        with self.assertRaisesRegex(ValueError,"complete"):
            score(book,Case())

    def test_incomplete_or_duplicate_control_manifest_is_rejected(self):
        controls=[{"seed":seed,"variant":variant,"policy":policy} for seed in SEEDS
                  for variant in ("standard","perturbed") for policy in POLICIES]
        with TemporaryDirectory() as path:
            root=Path(path)
            for invalid in (controls[:-1],controls+[controls[-1]]):
                (root/"calibration.json").write_text(json.dumps(invalid))
                with self.assertRaisesRegex(ValueError,"Exactly one run"):
                    make_certificate(root/"admission.json",root,{}, {},None)

    def test_incomplete_book_rejected(self):
        value=perfect_ledger()
        value["waves"].pop()
        with self.assertRaisesRegex(ValueError,"complete"):
            score(value,Case())
