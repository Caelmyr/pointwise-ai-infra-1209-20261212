import unittest

from tests.kit import WorkbenchTest
from flowguard.reconcile.service import (check, direct, header,
                                         needs_header_recheck,
                                         needs_zone_recheck, outside,
                                         rechecks, sources)


class TestReconcile(WorkbenchTest):
    def test_header_scope_marks_unverified_zone_as_extrapolated(self):
        _, _, _, mixed = self.mixed_event()
        bundle = self.send("evidence", evidence=mixed["evidence"])
        result = header(bundle)
        self.assertEqual(result["extrapolated_zones"], ["south"])
        self.assertEqual(result["unresolved_zones"], ["south"])

    def test_direct_scope_contains_only_independently_verified_zone(self):
        _, _, _, mixed = self.mixed_event()
        bundle = self.send("evidence", evidence=mixed["evidence"])
        result = direct(bundle)
        self.assertEqual(result["direct_zones"], ["north"])
        self.assertEqual(result["unresolved_zones"], [])

    def test_outside_scope_keeps_unverified_zone_blocked(self):
        _, _, _, mixed = self.mixed_event()
        bundle = self.send("evidence", evidence=mixed["evidence"])
        self.assertEqual(outside(bundle, ["north"]), ("south",))

    def test_recheck_flags_distinguish_policy_consequences(self):
        _, _, _, mixed = self.mixed_event()
        bundle = self.send("evidence", evidence=mixed["evidence"])
        self.assertTrue(needs_header_recheck(bundle, ["north", "south"]))
        self.assertTrue(needs_zone_recheck(bundle, ["north"]))
        self.assertEqual(rechecks(bundle, ["north"])["zones"], ("south",))

    def test_scope_sources_include_direct_reference_only(self):
        _, _, _, mixed = self.mixed_event()
        bundle = self.send("evidence", evidence=mixed["evidence"])
        names = sorted(sources(bundle, ["north"]))
        self.assertEqual(names, ["clamp:north", "primary:north"])

    def test_scope_cannot_name_foreign_zone(self):
        _, _, _, mixed = self.mixed_event()
        bundle = self.send("evidence", evidence=mixed["evidence"])
        with self.assertRaisesRegex(ValueError, "evidence zones"):
            check(bundle, ["roof"])
