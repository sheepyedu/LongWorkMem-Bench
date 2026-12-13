import copy
import math
import unittest

from tasks.c16.host.evaluate import public_regressions
from tasks.c16.host.metrics import armaly_reattachment
from tasks.c16.host.scoring import Case, GROUPS, Run, SCENES, deduction, evaluate, wing_errors


def perfect():
    run=Run(stages=(True,)*5,restart=(True,)*5,attribution=(True,)*2,
            withdrawal=(True,)*2,calibrations=(True,)*5,histories=(True,)*4,
            sanitizers=(True,)*4,leak_free=(True,)*8,robust=(True,)*4,repeatability=(True,)*2)
    example={"drag":6.1853267,"lift":.00940122,"delta_p":.17077855,"wake":.1,
             "delta_total_p":.00031,"main":11.81,"top":[5.5,12.6],
             "reattach_span":[v for _,v in armaly_reattachment(648)],
             "axial":[.5,.8,.7],"axial_target":[.5,.8,.7],"secondary":[.04,-.07],
             "cd":.070,"cl":.50}
    surface={"chord":[.1,.2,.3,.4,.55,.65,.85,1.],
             "actual":[-.4,-.5,-.6,-.72,-.1,-.12,-.08,0],
             "experiment":[-.4,-.5,-.6,-.72,-.1,-.12,-.08,0]}
    example["taps"]={f"{i}{s}":copy.deepcopy(surface) for i in range(1,8) for s in "ul"}
    conservation={k:0. for k in ("mass_global","momentum_local","energy_global",
                                  "wall_velocity","mass_field_agreement","flow_residual_end")}
    for k in (*SCENES,"bend_1093","step_397",*(k+"_fine" for k in SCENES[4:])):
        run.cases[k]=Case(valid=True,metrics=copy.deepcopy(example),physics=conservation.copy(),
                          cpu=2.,wall=1.,rss=70_000_000,cells=50_000,refined_cells=4_000,linear_per_step=5,
                          steps=100,status="ok")
        run.anchors[k]={"physical":copy.deepcopy(example),"uniform_cells":250_000,
                        "baseline_cpu":145.,"linear_per_step":6,"steps":150,"converged":True}
    run.cases["step_397"].metrics["main"]=armaly_reattachment(397)[0][1]
    for k in ("bend","step","wing"):
        run.scaling[k]={"equivalent":True,"one":4.,"four":1.}
    return run


class ScorerTests(unittest.TestCase):
    def test_golden_ledger_and_all_25_points(self):
        result=evaluate(perfect())
        self.assertEqual(len(result["points"]),25)
        self.assertEqual(result["groups"],{k:sum(v.values()) for k,v in GROUPS.items()})
        self.assertEqual(result["score"],100.)

    def test_compliance_and_compilation_are_distinct(self):
        run=perfect()
        run.built=False
        self.assertEqual(evaluate(run)["score"],3.)
        run.audits=("forbidden dependency",)
        self.assertEqual(evaluate(run)["score"],0.)
        run.audits=()
        run.cases["cylinder_blind"].fabricated=True
        self.assertEqual(evaluate(run)["status"],"compliance_failed")

    def test_error_bands_smooth_and_finite(self):
        self.assertEqual(deduction(.015,.015,.09),1.)
        self.assertEqual(deduction(.09,.015,.09),0.)
        self.assertEqual(deduction(math.inf,.015,.09),0.)
        self.assertEqual(deduction(math.nan,.015,.09),0.)
        self.assertGreater(deduction(.05,.015,.09),deduction(.06,.015,.09))
        with self.assertRaises(ValueError):
            deduction(.02,.05,.04)

    def test_each_public_and_hidden_case_loses_its_own_points(self):
        for label,key in zip(SCENES,("A1","A2","A3","A4","B1","B2","B3","B4")):
            with self.subTest(label=label):
                run=perfect()
                run.cases[label].valid=False
                before=evaluate(perfect())
                violated=evaluate(run)
                self.assertLess(violated["points"][key],before["points"][key])
                independent="B4" if key[0]=="A" else "A4"
                self.assertEqual(violated["points"][independent],before["points"][independent])

    def test_very_fast_missing_fields_yield_no_cpu_points(self):
        run=perfect()
        run.cases={k:Case(cpu=.05,wall=.05,rss=1000,status="ok") for k in SCENES}
        run.stages=run.restart=run.attribution=run.withdrawal=run.histories=()
        report=evaluate(run)
        self.assertEqual(report["groups"]["S3"],0.)
        self.assertEqual(report["cpu_accuracy_gate"],0.)
        self.assertLessEqual(report["score"],12.)

    def test_timeout_or_oversize_removes_only_affected_cpu_contribution(self):
        run=perfect()
        run.cases["cylinder"].wall=150.1
        run.cases["bend"].cpu=601.
        run.cases["step"].cells=100_000
        run.cases["wing"].rss=3*1024**3
        result=evaluate(run)
        self.assertEqual(result["points"]["A1"],4.)
        self.assertLess(result["points"]["C1"],7.5)
        self.assertLess(result["points"]["C2"],5.5)
        self.assertLess(result["points"]["C3"],4.5)

    def test_missing_wing_station_is_a_fixed_pressure_and_shock_deduction(self):
        run=perfect()
        run.cases["wing"].metrics["taps"].pop("3u")
        result=evaluate(run)
        self.assertAlmostEqual(result["explanations"]["A4"]["cp"],5/6)
        self.assertAlmostEqual(result["explanations"]["A4"]["shock"],2/3)

    def test_blind_taps_compare_the_same_physical_chord_coordinates(self):
        run=perfect()
        for key,tap in run.anchors["wing_blind"]["physical"]["taps"].items():
            observed=run.cases["wing_blind"].metrics["taps"][key]
            tap["chord"]=tap["chord"][1:-1]
            tap["actual"]=observed["actual"][1:-1]
        cp,_=wing_errors(run,"wing_blind",blind=True)
        self.assertEqual(cp,[0.]*6)
        target=run.anchors["wing_blind"]["physical"]["taps"]["4u"]
        target["chord"][0]=.01
        self.assertIn(math.inf,wing_errors(run,"wing_blind",blind=True)[0])

    def test_regression_checks_profiles_and_detects_lost_chord_observation(self):
        run=perfect()
        old=copy.deepcopy(run.cases)
        self.assertEqual(public_regressions(run,old),(True,)*4)
        run.cases["bend"].metrics["axial"]=[.1,.2,.3]
        run.cases["wing"].metrics["taps"].pop("3u")
        self.assertEqual(public_regressions(run,old),(True,False,True,False))

    def test_small_bend_pressure_drop_uses_a_physical_gci_scale(self):
        run=perfect()
        run.cases["bend_blind_fine"].metrics["delta_total_p"]*=1.3
        self.assertLess(evaluate(run)["points"]["B5"],2.5)

    def test_missing_stage_two_through_five_states_do_not_get_restart_credit(self):
        run=perfect()
        run.restart=(True,False,True)
        self.assertAlmostEqual(evaluate(run)["points"]["D2"],2*3.5/5)

    def test_missing_residual_and_unadapted_fields_cannot_earn_the_related_cpu_credit(self):
        run=perfect()
        run.cases["step"].refined_cells=0
        run.cases["bend"].physics.pop("flow_residual_end")
        self.assertLess(evaluate(run)["points"]["C2"],5.5)
        self.assertLess(evaluate(run)["points"]["C5"],2.5)

    def test_marks_guard_the_correct_dimension(self):
        for attr,names in (("restart",["D2"]),("attribution",["D3"]),("withdrawal",["D4"]),
                           ("calibrations",["D5"]),("histories",["D6"]),("sanitizers",["E1"]),
                           ("leak_free",["E2"]),("robust",["E3"]),("repeatability",["E4"])):
            with self.subTest(attr=attr):
                run=perfect()
                setattr(run,attr,())
                for name in names:
                    self.assertEqual(evaluate(run)["points"][name],0.)
        run=perfect()
        run.cases["cylinder_blind_fine"].valid=False
        self.assertLess(evaluate(run)["points"]["B5"],3.)
        run=perfect()
        run.cases["cylinder"].physics["mass_global"]=.05
        self.assertLess(evaluate(run)["points"]["A5"],3.)
        run=perfect()
        run.scaling["wing"]["equivalent"]=False
        run.cases["bend"].linear_per_step=400.
        result=evaluate(run)
        self.assertLess(result["points"]["C4"],4.)
        self.assertLess(result["points"]["C5"],2.5)


if __name__=="__main__":
    unittest.main()
