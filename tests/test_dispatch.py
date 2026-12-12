import unittest
from copy import deepcopy

from tests.kit import WorkbenchTest
from flowguard.dispatch.contracts import WorkOrder
from flowguard.dispatch.service import grouped, scope, verify


class TestDispatch(WorkbenchTest):
    def test_unresolved_event_creates_active_orders_for_both_zones(self):
        _, _, orders = self.initial_event()
        self.assertEqual(orders["zones"]["north"][0]["kind"], "flow-diversion")
        self.assertEqual(orders["zones"]["south"][0]["status"], "active")

    def test_mixed_diagnosis_is_dispatched_by_fixed_adoption_policy(self):
        _, _, orders, mixed = self.mixed_event()
        adopted = self.send("dispatch", request="post-clamp",
                            diagnosis=mixed["digest"])
        self.assertEqual(adopted["policy"], "header-release")
        self.assertEqual(adopted["covered_zones"], ["north", "south"])
        self.assertEqual(adopted["retained_zones"], [])
        current = self.send("orders", request="post-clamp")
        self.assertEqual(current["active_zones"], [])
        # Every previous diversion order is superseded by one atomic dispatch.
        prior = self.send("orders", request="event-orders")
        self.assertEqual(prior["active_zones"], [])
        self.assertEqual(orders["zones"]["north"][0]["status"], "active")

    def test_adoption_policy_is_not_a_request_field(self):
        _, _, _, mixed = self.mixed_event()
        with self.assertRaisesRegex(ValueError, "unexpected fields"):
            self.send("dispatch", request="post-clamp",
                      diagnosis=mixed["digest"], policy="zone-partition")

    def test_zone_scope_builder_can_make_policy_specific_order(self):
        _, _, _, mixed = self.mixed_event()
        diagnosis = self.send("diagnosis", diagnosis=mixed["digest"])
        bundle = self.send("evidence", evidence=mixed["evidence"])
        order = scope(
            bundle, diagnosis, ["north"], "release", "cancelled", "release-north")
        self.assertEqual(order["north"]["status"], "cancelled")
        self.assertTrue(verify(order["north"], bundle, diagnosis))

    def test_order_checksum_detects_zone_tampering(self):
        self.initial_event()
        changed = deepcopy(
            next(iter(self.work.ledger.state().orders.values())))
        changed["zone"] = "south"
        with self.assertRaisesRegex(ValueError, "checksum"):
            WorkOrder.from_record(changed)

    def test_grouping_keeps_ticket_and_scope(self):
        self.initial_event()
        grouped_values = self.send(
            "orders", request="event-orders")["orders"]
        self.assertEqual(set(grouped_values), {"north", "south"})
        self.assertTrue(all(row[0]["ticket"].startswith("WG-")
                            for row in grouped_values.values()))

    def test_ticket_identity_is_stable_for_evidence(self):
        _, _, orders = self.initial_event()
        current = self.send("orders", request="event-orders")
        self.assertEqual(current["orders"], orders["zones"])
