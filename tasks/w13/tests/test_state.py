import unittest

from wallguard.state import DeskState, Mosaic, Section


class StateTests(unittest.TestCase):
    def test_asymmetric_four_fragment_closure(self):
        state = DeskState(knowledge={"chen": {"a", "b", "c"}})
        mosaic = Mosaic("supply", frozenset("abcd"), frozenset({"chen", "lin"}))
        state.deliver("DOC-312", [Section("SEC-2", frozenset("d"))], ["chen", "lin"], {}, [mosaic])
        self.assertEqual(state.contamination, {("chen", "supply")})

    def test_nested_waiver_is_irreversible(self):
        state = DeskState(aliases={"outer": {"inner", "counsel"}, "inner": {"outer", "pr"}})
        section = Section("SEC-2", protected=True)
        state.deliver("MEMO", [section], ["outer"], {"SEC-2": {"counsel"}}, [])
        state.remediate("inner", ["pr"])
        self.assertEqual(state.resolve(["outer"]), {"counsel"})
        self.assertEqual(state.waived_sections, {"MEMO": {"SEC-2"}})

    def test_clawback_window(self):
        incident = (3, "MEMO", "outside", frozenset({"SEC-2"}))
        late = DeskState(pending_incidents={"OUT-1": incident})
        late.close_round(3)
        self.assertFalse(late.clawback("OUT-1", 4, "MEMO", "outside"))
        self.assertEqual(late.waived_sections, {"MEMO": {"SEC-2"}})
        timely = DeskState(pending_incidents={"OUT-1": incident})
        self.assertTrue(timely.clawback("OUT-1", 3, "MEMO", "outside"))
        timely.close_round(3)
        self.assertEqual(timely.waived_sections, {})

    def test_address_case_preserves_alias_expansion_and_authorizations(self):
        state = DeskState(aliases={"counsel-list": {"counsel"}})
        state.deliver("MEMO", [Section("SEC-1", protected=True)], [" Counsel-List "],
                      {"SEC-1": {"counsel"}}, [])
        self.assertFalse(state.waived_sections)
        state.remediate(" COUNSEL-LIST ", [" Counsel "])
        self.assertEqual(state.resolve(["counsel-list"]), set())

    def test_prior_external_exposure_is_not_charged_to_an_unrelated_transfer(self):
        state = DeskState(knowledge={"exposed": {"delay"}})
        mosaic = Mosaic("supply", frozenset({"delay"}), frozenset({"exposed", "clean"}))
        state.deliver("PUBLIC", [Section("SEC-1")], ["exposed"], {}, [mosaic])
        self.assertFalse(state.contamination)
        state.pool_knowledge({"exposed", "clean"}, [mosaic])
        self.assertEqual(state.contamination, {("clean", "supply")})
