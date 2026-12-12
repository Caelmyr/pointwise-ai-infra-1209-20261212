import unittest
from copy import deepcopy

from tests.kit import config_record, receipt
from flowguard.baseline.service import build
from flowguard.drift.service import counts, evaluate, load, worst_bps, zones
from flowguard.intake.service import configure, receive


class TestDrift(unittest.TestCase):
    def setUp(self):
        self.config = configure(config_record())
        baseline_receipts = [
            receive(receipt(zone), self.config)
            for zone in self.config["zones"]
        ]
        self.baseline = build(
            self.config, baseline_receipts, "primary", 1)
        self.current = baseline_receipts + [
            receive(receipt(zone, generation=2, header_generation=2,
                            pressure=125), self.config)
            for zone in self.config["zones"]
        ]

    def diagnose(self, clamp=None):
        values = list(self.current)
        if clamp is not None:
            values.append(receive(receipt(
                "north", source="clamp", generation=2,
                header_generation=2, pressure=100), self.config))
        return evaluate(self.config, self.baseline, values, values, 2)

    def test_two_unresolved_alerts_are_grouped(self):
        record = self.diagnose()
        self.assertEqual(record["common_group"], ["north", "south"])
        self.assertEqual(zones(record, "unresolved"), ("north", "south"))
        self.assertEqual(counts(record), {"unresolved": 2})
        self.assertEqual(worst_bps(record), 2000)

    def test_common_reference_falsifies_primary_alert(self):
        record = self.diagnose(clamp=True)
        self.assertEqual(record["findings"]["north"]["status"], "falsified")
        self.assertTrue(record["common_offset_possible"])

    def test_reference_also_drifting_confirms_physical_change(self):
        values = [
            receive(receipt(zone, generation=2, header_generation=2,
                            pressure=125), self.config)
            for zone in self.config["zones"]
        ]
        values.append(receive(receipt(
            "north", source="clamp", generation=2,
            header_generation=2, pressure=125), self.config))
        record = evaluate(self.config, self.baseline, values, values, 2)
        self.assertEqual(record["findings"]["north"]["status"], "confirmed")
        self.assertFalse(record["common_offset_possible"])

    def test_stable_generation_does_not_alert(self):
        record = evaluate(
            self.config, self.baseline, self.current[:2], self.current[:2], 1)
        self.assertEqual(counts(record), {"stable": 2})

    def test_sample_order_does_not_change_diagnosis(self):
        record = self.diagnose(clamp=True)
        shuffled = deepcopy(self.current)
        for item in shuffled:
            item["rows"].reverse()
        values = shuffled + [receive(receipt(
            "north", source="clamp", generation=2,
            header_generation=2, pressure=100), self.config)]
        again = evaluate(self.config, self.baseline, values, values, 2)
        self.assertEqual(again["digest"], record["digest"])

    def test_header_generation_mismatch_is_rejected(self):
        values = list(self.current)
        values[-1] = receive(receipt(
            "south", generation=2, header_generation=3, pressure=125),
            self.config)
        with self.assertRaisesRegex(ValueError, "header generations"):
            evaluate(self.config, self.baseline, values, values, 2)

    def test_record_checksum_detects_finding_tampering(self):
        record = self.diagnose(clamp=True)
        changed = deepcopy(record)
        changed["findings"]["north"]["status"] = "unresolved"
        with self.assertRaisesRegex(ValueError, "checksum"):
            load(changed)
