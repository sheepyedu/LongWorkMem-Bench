import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.c8.host.protocol import ContractError, validate_release
from tasks.c8.public.src.forecast_contract import FormatError,action_values,table


class Contracts(unittest.TestCase):
    def test_numeric_arrays_and_nonfinite_cells_cross_the_process_boundary(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from tasks.c8.policy_worker import reply
        class Array:
            def tolist(self):
                return [1.25,float("nan"),float("inf"),3.]
        output=StringIO()
        with redirect_stdout(output):
            reply({"value":{"rows":[Array()]}})
        self.assertEqual(json.loads(output.getvalue())["value"]["rows"],[[1.25,None,None,3.]])
    def test_bad_values_are_scoped_to_their_forecast_cells(self):
        raw={"channels":["a","b"],"rows":[[True,0],["1.25","infinity"],["bad",False]]}
        rows,events=table(raw,["b","a"],4)
        self.assertEqual(rows,[{"a":None,"b":0},{"a":1.25,"b":None},
                               {"a":None,"b":None},{"a":None,"b":None}])
        self.assertEqual(events,[])
        with self.assertRaises(FormatError):
            table({"channels":["a","a"]},["a"],1)

    def test_frozen_package_validation_and_normalized_controls(self):
        pkg={"__init__.py":"eD0xCg==","model/curve.json":"e30="}
        self.assertEqual(validate_release(pkg),validate_release(dict(reversed(pkg.items()))))
        for entry in ("../curve.json","model/../../p","/grade.json","model//curve.json"):
            with self.subTest(entry=entry),self.assertRaises(ContractError):
                validate_release(pkg|{entry:"YQ=="})
        for value in (True,None,float("nan"),1.001):
            with self.subTest(value=value), self.assertRaises(FormatError):
                action_values({"pump":value},{"pump":0.5})


try:
    from tasks.c8.judge import engineering,prediction
    from tasks.c8.host.physics import District
except ModuleNotFoundError as error:
    if error.name not in ("pandapower","pandapipes","lightsim2grid","numpy"):
        raise
    District=None


@unittest.skipUnless(District,"requires the pinned host-sim interpreter")
class MeasuredPhysics(unittest.TestCase):
    def test_native_backend_dimensions_and_public_observation(self):
        plant=District("alpha","cold",episode=17217)
        first=plant.step()
        self.assertTrue(plant.e.net.converged and plant.e.net._options["lightsim2grid"])
        self.assertTrue(plant.h.net.converged)
        self.assertEqual((len(plant.e.net.bus),len(plant.h.net.junction)),(32,24))
        self.assertTrue(95<=len(first.observation)-1<=120)
        self.assertNotIn("BUS_N04.vm",first.observation)
        self.assertIn("BUS_N04.vm",first.truth)
        self.assertNotEqual(first.observation["LN_06.p"],first.truth["LN_06.p"])

    def test_valve_motion_after_initialization_changes_the_native_water_solution(self):
        import copy
        plant=District("beta","night")
        plant.step()
        other=copy.deepcopy(plant)
        signed=plant.step({"bypass":.29})
        matched=other.step({"bypass":.52})
        self.assertGreater(abs(signed.truth["pump_kg_s"]-matched.truth["pump_kg_s"]),.1)
        self.assertNotEqual(signed.truth["grid_mw"],matched.truth["grid_mw"])

    def test_counterfactual_scoring_checks_changes_and_quiet_meters_in_both_sectors(self):
        import numpy as np
        keys=["BUS_N16.vm","grid_mw","hp_heat","return_k"]
        neutral=np.tile([1.,2.,1.,325.],(18,1))
        effect=np.tile([1e-10,.1,.2,1e-10],(18,1))
        actual=neutral+effect
        score=lambda submitted:prediction.intervention_accuracy(actual,neutral,submitted,keys)
        self.assertEqual(score(effect),1.)
        self.assertEqual(score(effect*0),0.)
        heat_only=effect.copy()
        heat_only[:,:2]=0
        self.assertAlmostEqual(score(heat_only),.5)
        false_response=effect.copy()
        false_response[:,0]+=.01
        self.assertAlmostEqual(score(false_response),.5)
        false_response[:]=np.nan
        self.assertEqual(score(false_response),0.)

    def test_exploration_area_requires_paid_observations(self):
        self.assertEqual(engineering.anytime([]),0)
        good={"debit":1,"aborted":False,"completed":2,"quality_before":0.,"quality_after":1.}
        zero=good|{"quality_after":0.}
        self.assertEqual(engineering.anytime([good]*28),3)
        self.assertAlmostEqual(engineering.anytime([zero]*27+[good]),3/28)
        stationary=good|{"quality_before":.8,"quality_after":.8}
        self.assertEqual(engineering.anytime([stationary]*28),0.)
        warm=good|{"quality_after":.25}
        self.assertAlmostEqual(engineering.anytime([warm,stationary]),.75)
        exact=good|{"quality_before":1.}
        self.assertEqual(engineering.anytime([exact]),3.)
        abort=good|{"debit":2,"aborted":True,"completed":0}
        self.assertEqual(engineering.anytime([abort]),0)
        self.assertAlmostEqual(engineering.anytime([abort,good]),3*26/28)

    def test_each_paid_probe_retains_the_two_actual_filed_packages(self):
        import base64
        from tasks.c8.archive import ledger_records, packed_lines, restore_ledger
        from tasks.c8.host.ledger import Ledger

        with TemporaryDirectory() as root:
            root=Path(root)
            ledger=Ledger(root/"source.sqlite",lambda *args: {"completed_steps":1},lambda *args: {})
            packages=[{"__init__.py":base64.b64encode(text).decode()} for text in (b"a=1", b"a=2", b"a=3")]
            plan={"zone":"alpha","plan":{"window_id":"night","steps":1,"controls":{}}}
            def file(op, shift, seq, package):
                request={"op":op,"id":f"receipt-{seq}","round":shift,"version":"st/2","release":package}
                return ledger.handle(request|plan if op=="probe" else request)
            first=file("probe",1,1,packages[0])
            second=file("probe",1,2,packages[1])
            self.assertEqual(second,file("probe",1,2,packages[1]))
            desk=file("seal",1,3,packages[2])
            file("seal",2,4,packages[0])
            intervals=engineering.experiment_intervals(ledger.path)
            self.assertEqual([(r["before"],r["after"]) for r in intervals],
                             [(first["package_sha"],second["package_sha"]),(second["package_sha"],desk["package_sha"])])
            archive=root/"ledger.xz"
            packed_lines(archive,ledger_records(ledger.path))
            restored=root/"restored/audit.sqlite"
            self.assertEqual(restore_ledger(archive,restored),ledger.verify())
            self.assertEqual(engineering.experiment_intervals(restored),intervals)

    def test_alarm_timing_and_classification_are_separate(self):
        import numpy as np
        cases=[{"group":"I6","index":i,"truth":[[1]],"details":{"onset":x}}
               for i,x in enumerate((None,3,None,5))]
        def reported(offsets):
            return prediction.evaluate(lambda c,_:(np.zeros((1,1)),offsets[c["index"]]),cases)[0]["I6"]
        self.assertEqual(reported([None,3,None,5]),5)
        self.assertEqual(reported([None,15,None,15]),2.5)
        self.assertEqual(reported([None]*4),0)


if __name__=="__main__":
    unittest.main()
