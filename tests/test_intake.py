import unittest
from copy import deepcopy

from tests.kit import config_record, receipt, rows
from flowguard.intake.service import configure, inventory, receive


class TestIntake(unittest.TestCase):
    def setUp(self):
        self.config = configure(config_record())

    def test_config_sorts_zones_and_preserves_tolerance(self):
        raw = config_record()
        raw["zones"] = ["south", "north"]
        result = configure(raw)
        self.assertEqual(result["zones"], ["north", "south"])
        self.assertEqual(result["tolerance_bps"], 300)

    def test_chunk_order_does_not_change_receipt_identity(self):
        source = rows("north", 1)
        first = receive(receipt("north", chunks=[source]), self.config)
        second = receive(
            receipt("north", chunks=[source[5:], source[:5][::-1]]),
            self.config)
        self.assertEqual(first["digest"], second["digest"])

    def test_duplicate_identical_sample_is_collapsed(self):
        values = rows("north", 1, count=2)
        record = receive(receipt(
            "north", chunks=[[values[0], values[0], values[1]]]), self.config)
        self.assertEqual(len(record["rows"]), 2)

    def test_conflicting_duplicate_is_rejected(self):
        values = rows("north", 1, count=2)
        changed = deepcopy(values[0])
        changed["flow"] += 1
        with self.assertRaisesRegex(ValueError, "conflicting"):
            receive(receipt("north", chunks=[[values[0], changed]]), self.config)

    def test_source_zone_and_cycle_grid_are_validated(self):
        with self.assertRaisesRegex(ValueError, "source"):
            receive(receipt("north", source="manual"), self.config)
        with self.assertRaisesRegex(ValueError, "undeclared"):
            receive(receipt("roof"), self.config)
        bad = rows("north", 1)
        bad[0]["elapsed"] = 50
        with self.assertRaisesRegex(ValueError, "cycle grid"):
            receive(receipt("north", chunks=[bad]), self.config)

    def test_inventory_keeps_primary_and_reference_generations_separate(self):
        primary = receive(receipt("north", generation=2), self.config)
        clamp = receive(
            receipt("north", source="clamp", generation=2), self.config)
        result = inventory([primary, clamp], self.config)
        self.assertEqual(result["north"]["primary"], [2])
        self.assertEqual(result["north"]["clamp"], [2])

    def test_empty_measurement_receipt_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "no samples"):
            receive(receipt("north", chunks=[[]]), self.config)
