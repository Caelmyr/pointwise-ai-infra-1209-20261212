import unittest
from copy import deepcopy

from tests.kit import WorkbenchTest, receipt
from flowguard.evidence.service import load, policies, scope, verify


class TestEvidence(WorkbenchTest):
    def test_initial_unresolved_evidence_has_no_release_policy(self):
        _, diagnosis, _ = self.initial_event()
        bundle = self.send("evidence", evidence=diagnosis["evidence"])
        self.assertEqual(policies(bundle), {
            "header-release": False,
            "zone-partition": False,
        })
        self.assertEqual(set(scope(bundle)["uncertain"]), {"north", "south"})

    def test_common_reference_makes_both_policies_available(self):
        _, _, _, mixed = self.mixed_event()
        bundle = self.send("evidence", evidence=mixed["evidence"])
        self.assertEqual(policies(bundle), {
            "header-release": True,
            "zone-partition": True,
        })
        self.assertEqual(scope(bundle)["header"], ["north", "south"])

    def test_bundle_must_match_current_diagnosis_handle(self):
        _, initial, _, mixed = self.mixed_event()
        initial_record = self.send(
            "diagnosis", diagnosis=initial["digest"])
        bundle = self.send("evidence", evidence=mixed["evidence"])
        with self.assertRaisesRegex(ValueError, "another diagnosis"):
            verify(bundle, initial_record)

    def test_bundle_checksum_detects_scope_tampering(self):
        _, _, _, mixed = self.mixed_event()
        bundle = deepcopy(self.send("evidence", evidence=mixed["evidence"]))
        bundle["uncertain_zones"] = []
        with self.assertRaisesRegex(ValueError, "checksum"):
            load(bundle)

    def test_direct_and_uncertain_scope_are_distinct(self):
        _, _, _, mixed = self.mixed_event()
        bundle = self.send("evidence", evidence=mixed["evidence"])
        self.assertIn("north", bundle["direct_zones"])
        self.assertIn("south", bundle["uncertain_zones"])
        self.assertEqual(bundle["common_group"], ["north", "south"])

    def test_initial_event_receipts_remain_available(self):
        _, diagnosis, _ = self.initial_event()
        inventory = self.send("inventory")
        self.assertEqual(inventory["north"]["primary"], [1, 2])
        self.assertEqual(inventory["south"]["primary"], [1, 2])
        self.assertIn("north", diagnosis["findings"])
