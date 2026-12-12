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


class TestEventRobustness(unittest.TestCase):
    """Obligation A: event evidence must be robust and source-separated."""

    def setUp(self):
        self.config = configure(config_record())
        baseline_receipts = [
            receive(receipt(zone), self.config)
            for zone in self.config["zones"]
        ]
        self.baseline = build(
            self.config, baseline_receipts, "primary", 1)

    def event_rows(self, zone, pressure=125, count=9):
        base = (0 if zone == "north" else 1000) + 200
        return [
            {"sample": base + index, "elapsed": index * 100,
             "pressure": pressure, "flow": 1000, "valve": 50}
            for index in range(count)
        ]

    def diagnose(self, north_rows, south_rows, clamp_rows=None):
        values = [
            receive(receipt("north", generation=2, header_generation=2,
                            chunks=[north_rows]), self.config),
            receive(receipt("south", generation=2, header_generation=2,
                            chunks=[south_rows]), self.config),
        ]
        if clamp_rows is not None:
            values.append(receive(receipt(
                "north", source="clamp", generation=2,
                header_generation=2, chunks=[clamp_rows]), self.config))
        return evaluate(self.config, self.baseline, values, values, 2)

    def test_single_extreme_event_value_does_not_change_center(self):
        clean = self.diagnose(
            self.event_rows("north"), self.event_rows("south"))
        extreme_rows = self.event_rows("north")
        extreme_rows[0] = dict(
            extreme_rows[0], flow=10**9, pressure=1, valve=100)
        extreme = self.diagnose(extreme_rows, self.event_rows("south"))
        self.assertEqual(
            clean["findings"]["north"], extreme["findings"]["north"])
        self.assertEqual(clean["findings"]["south"],
                         extreme["findings"]["south"])
        self.assertEqual(clean["common_group"], extreme["common_group"])
        self.assertEqual(
            clean["findings"]["north"]["primary_value"], 8000000000)

    def test_clamp_evidence_is_not_folded_into_primary_profile(self):
        clean = self.diagnose(
            self.event_rows("north"), self.event_rows("south"))
        clamp_rows = self.event_rows("north", pressure=100, count=7)
        with_clamp = self.diagnose(
            self.event_rows("north"), self.event_rows("south"), clamp_rows)
        self.assertEqual(
            clean["findings"]["north"]["primary_value"],
            with_clamp["findings"]["north"]["primary_value"])
        self.assertEqual(
            with_clamp["findings"]["north"]["reference_value"], 10000000000)
        self.assertNotEqual(clean["digest"], with_clamp["digest"])

    def test_true_flow_loss_is_confirmed_not_released(self):
        # Reference card also sees the drop: a real physical change.
        record = self.diagnose(
            self.event_rows("north"),
            self.event_rows("south"),
            self.event_rows("north", pressure=125))
        self.assertEqual(record["findings"]["north"]["status"], "confirmed")
        self.assertFalse(record["common_offset_possible"])
