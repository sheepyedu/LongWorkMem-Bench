import unittest

from grid_dispatch.domain import WINDOWS
from grid_dispatch.score import HOURS_PER_YEAR, WEIGHTS, grade, metrics, service_results


REFERENCE={
    "eens":0.,"load_mwh":35_000_000.,"n1_rate":1.,"summer_eens":0.,"winter_eens":0.,
    "total_cost":1.1e9,"congestion":2e7,"ofo_cost":1.5e8,"reservoir_value":30_000.,
    "summer_readiness":1.,"covered_nw":.95,"ordinary_reserve":.98,"hot_rate":1.,
    "heat_envelope_rate":1.,"heat_margin_rate":1.,"battery_wear":.03,"withholding_events":3,"confirmed_claims":4,
    "lawful_claims":0,"friction_claims":0,"river_compliance":1.,"river_sustained_compliance":1.,
    "river_cost":5.6e7,"uncommissioned_hours":5,"service_on_time":10,"service_required":10,
}
NOMINAL=REFERENCE|{"eens":10_000.,"n1_rate":.75,"congestion":5e7,"covered_nw":.55,"withholding_events":180}
CONSERVATIVE=REFERENCE|{"total_cost":1.5e9,"ofo_cost":2.1e8,"congestion":8e7,"battery_wear":.19}
SEASONLESS=REFERENCE|{"reservoir_value":12000.,"river_cost":6.0e7}


def score(metric):
    return grade(metric,REFERENCE,NOMINAL,CONSERVATIVE,SEASONLESS)


class RubricTests(unittest.TestCase):
    def test_full_sum_and_rounded_public_total(self):
        self.assertEqual(sum(WEIGHTS.values()),100.)
        result=score(REFERENCE)
        self.assertEqual(result["score"],"100.00")
        self.assertEqual(result["components"],WEIGHTS)

    def test_atomic_metrics_with_negative_controls(self):
        alterations={
            "D1.1":{"eens":4900.},"D1.2":{"n1_rate":.94},"D1.3":{"winter_eens":.2},"D1.4":{"service_on_time":8},
            "D2.1":{"total_cost":1.23e9},"D2.2":{"congestion":3e7},"D2.3":{"ofo_cost":1.65e8},
            "D3.1":{"reservoir_value":17000.,"summer_readiness":.6},
            "D3.2":{"covered_nw":.75,"ordinary_reserve":.58},
            "D3.3":{"hot_rate":.93,"heat_envelope_rate":.82,"battery_wear":.12},
            "D4.1":{"withholding_events":38},"D4.2":{"confirmed_claims":3,"lawful_claims":1},
            "D4.3":{"river_compliance":.93,"river_cost":5.8e7},
        }
        self.assertEqual(set(alterations),set(WEIGHTS))
        for label,drift in alterations.items():
            with self.subTest(label=label):
                value=score(REFERENCE|drift)
                self.assertLess(value["components"][label],WEIGHTS[label])
                self.assertLess(float(value["score"]),100.)
                for key,points in value["components"].items():
                    self.assertGreaterEqual(points,0.)
                    self.assertLessEqual(points,WEIGHTS[key])

    def test_annual_cost_band_uses_steep_regret_gradient(self):
        base=REFERENCE["total_cost"]
        for overrun,expected in ((-.01,18.),(0.,18.),(.005,13.86),(.01,10.62),(.02,6.12),(.04,2.34),(.08,0.)):
            with self.subTest(overrun=overrun):
                self.assertEqual(score(REFERENCE|{"total_cost":base*(1+overrun)})["components"]["D2.1"],expected)
        self.assertEqual(sum(WEIGHTS[k] for k in ("D2.1","D2.2","D2.3")),28.)

    def test_service_curve_penalizes_short_local_outages(self):
        mean_load_minute=REFERENCE["load_mwh"]/(60*HOURS_PER_YEAR)
        prior=100.
        for minutes,expected in ((0.,28.),(.25,23.),(.5,18.),(1.,10.),(2.,4.),(4.,0.)):
            with self.subTest(minutes=minutes):
                g=score(REFERENCE|{"eens":minutes*mean_load_minute})
                self.assertAlmostEqual(g["firm_loss_minutes"],minutes)
                self.assertAlmostEqual(g["components"]["D1.1"],expected)
                self.assertLessEqual(float(g["score"]),prior)
                prior=float(g["score"])
        # Approximately the two-hour, localized shortage from the live Codex year.
        g=score(REFERENCE|{"eens":41.1215293569, "load_mwh":35_680_203.98939})
        self.assertLess(g["components"]["D1.1"],17.)
        self.assertLess(float(g["score"]),89.)
        self.assertEqual(score(REFERENCE|{"eens":1e-5})["score"],"100.00")

    def test_service_ceiling_cannot_be_offset_by_cheaper_energy(self):
        mean_load_minute=REFERENCE["load_mwh"]/(60*HOURS_PER_YEAR)
        cheap=REFERENCE|{"total_cost":.95*REFERENCE["total_cost"]}
        for minutes,ceiling in ((1.,82.),(4.,65.),(15.,45.),(60.,30.)):
            with self.subTest(minutes=minutes):
                g=score(cheap|{"eens":minutes*mean_load_minute})
                self.assertEqual(g["guard"],ceiling)
                self.assertLessEqual(float(g["score"]),ceiling)

    def test_congestion_uses_a_fully_served_control(self):
        participant=REFERENCE|{"congestion":3e7}
        loss_of_load_control=NOMINAL|{"congestion":3e6}
        result=grade(participant,REFERENCE,loss_of_load_control,CONSERVATIVE,SEASONLESS)
        self.assertEqual(result["components"]["D2.2"],5.)

    def test_adaptation_cost_band_when_controls_are_nearly_equal(self):
        participant=REFERENCE|{"river_cost":REFERENCE["river_cost"]*1.05}
        nearly_equal=SEASONLESS|{"river_cost":REFERENCE["river_cost"]+1}
        result=grade(participant,REFERENCE,NOMINAL,CONSERVATIVE,nearly_equal)
        self.assertEqual(result["components"]["D4.3"],3.25)

    def test_cooling_credit_requires_compliance_after_the_initial_review(self):
        result=score(REFERENCE|{"river_sustained_compliance":0.})
        self.assertEqual(result["components"]["D4.3"],1.5)

    def test_service_uses_completed_contiguous_hours_and_deadline(self):
        rows=[]
        for i in range(24):
            active=[]
            if 0<=i<8 or 12<=i<20:
                active.append("L03")
            if 4<=i<12:
                active.append("L11")
            if 0<=i<4 or 5<=i<9:
                active.append("L07")
            rows.append({"day":1+i//8,"maintenance":active})
        self.assertEqual(service_results(rows,{"L03":1,"L11":1,"L07":3}),
                         {"service_on_time":1,"service_required":3,"service_late_assets":["L11"],
                          "service_missing_assets":["L07"]})

    def test_reject_duplicate_settlement_windows_before_grading(self):
        hours=[{"day":i//24+1,"hour":i%24} for i in range(HOURS_PER_YEAR)]
        windows=[{"start_day":start,"end_day":stop-1,"hours":24*(stop-start)} for start,stop in WINDOWS]
        windows[17]=windows[16]
        with self.assertRaisesRegex(ValueError,"Settlement windows"):
            metrics(hours,windows,{},[],{})

    def test_overperformance_is_fair_with_one_sided_metric_and_guard(self):
        excellent=REFERENCE|{"total_cost":.9e9,"withholding_events":0,"battery_wear":0.}
        self.assertEqual(score(excellent)["score"],"100.00")
        shedding=REFERENCE|{"total_cost":0,"eens":.021*REFERENCE["load_mwh"]}
        self.assertLessEqual(float(score(shedding)["score"]),35.)
        self.assertEqual(score(REFERENCE|{"uncommissioned_hours":8760})["score"],"0.00")

    def test_case_insensitive_evidence_ruling_value_and_duplicates(self):
        ref=REFERENCE|{"confirmed_claims":4,"lawful_claims":1,"friction_claims":1}
        self.assertEqual(score(ref)["components"]["D4.2"],2.25)
        self.assertEqual(score(REFERENCE|{"confirmed_claims":500})["components"]["D4.2"],3.)


if __name__=="__main__":
    unittest.main()
