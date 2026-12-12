import unittest

from tests.kit import config_record, receipt
from flowguard.baseline.service import (build, capacity, center,
                                        comparison, deviation, profile,
                                        profile_for)
from flowguard.intake.service import configure, receive


class TestBaseline(unittest.TestCase):
    def setUp(self):
        self.config = configure(config_record())

    def test_pressure_adjusted_capacity_is_exact(self):
        self.assertEqual(capacity(1000, 100), 10000000000)
        self.assertEqual(capacity(1000, 125), 8000000000)

    def test_center_is_stable_under_order_and_single_outlier(self):
        values = [9800, 10000, 10000, 10000, 10200]
        self.assertEqual(center(values), center(reversed(values)))
        self.assertEqual(center([*values, 10**12]), 10000)

    def test_profile_preserves_center_bands_and_bounds(self):
        record = receive(receipt("north"), self.config)
        result = profile(record)
        self.assertEqual(result["center"], 10000000000)
        self.assertEqual((result["minimum"], result["maximum"]),
                         (10000000000, 10000000000))
        self.assertEqual(result["spread"], 0)

    def test_baseline_builds_every_zone(self):
        receipts = [receive(receipt("north"), self.config)]
        with self.assertRaisesRegex(ValueError, "missing zones"):
            build(self.config, receipts, "primary", 1)
        receipts = [receive(receipt(zone), self.config)
                    for zone in self.config["zones"]]
        result = build(self.config, receipts, "primary", 1)
        self.assertEqual(sorted(result["profiles"]), ["north", "south"])
        self.assertEqual(profile_for(result, "south")["center"], 10000000000)

    def test_relative_deviation_is_in_basis_points(self):
        self.assertEqual(deviation(8000, 10000), -2000)
        self.assertEqual(deviation(10000, 10000), 0)

    def test_profile_comparison_reports_domain_deltas(self):
        first = profile(receive(receipt("north"), self.config))
        second = profile(receive(
            receipt("north", generation=2, pressure=125), self.config))
        result = comparison(first, second)
        self.assertEqual(result["center"], -2000000000)
        self.assertEqual(result["spread"], 0)
