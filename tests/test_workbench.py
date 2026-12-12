import unittest

from tests.kit import WorkbenchTest, config_record, receipt
from flowguard.__main__ import respond
from flowguard.ledger.contracts import Conflict
from flowguard.workbench import Workbench


class TestWorkbench(WorkbenchTest):
    def test_full_initial_chain_creates_and_restarts_with_orders(self):
        _, _, orders = self.initial_event()
        restarted = Workbench(self.path)
        current = restarted.execute("orders", {})
        self.assertEqual(current["active_zones"], ["north", "south"])
        self.assertEqual(current["orders"], orders["zones"])

    def test_mixed_event_supersedes_initial_active_orders_atomically(self):
        _, _, _, mixed = self.mixed_event()
        adopted = self.send("dispatch", request="post-clamp",
                            diagnosis=mixed["digest"])
        self.assertEqual(adopted["policy"], "header-release")
        self.assertEqual(self.send("orders")["active_zones"], [])
        status = self.send("status")
        self.assertEqual(status["active"]["policy"], "header-release")
        self.assertEqual(status["active"]["measurement_generation"], 2)
        self.assertEqual(status["obligations"][0]["zone"], "south")

    def test_failed_dispatch_leaves_active_orders_untouched(self):
        _, diagnosis, _ = self.initial_event()
        before = self.send("orders")
        with self.assertRaises(ValueError):
            self.send("dispatch", request="missing", diagnosis="no-such-digest")
        self.assertEqual(self.send("orders"), before)

    def test_dispatch_request_replay_is_idempotent(self):
        _, diagnosis, first = self.initial_event()
        generation = self.send("status")["generation"]
        again = self.send("dispatch", request="event-orders",
                          diagnosis=diagnosis["digest"])
        self.assertEqual(again, first)
        self.assertEqual(self.send("status")["generation"], generation)

    def test_request_cannot_be_reused_for_new_diagnosis(self):
        _, _, _, mixed = self.mixed_event()
        with self.assertRaisesRegex(ValueError, "already used"):
            self.send("dispatch", request="event-orders",
                      diagnosis=mixed["digest"])

    def test_http_route_dispatch_exposes_work_order_actions(self):
        self.assertEqual(respond(self.work, "GET", "/healthz", {}),
                         (200, {"status": "ready"}))
        routes = respond(self.work, "GET", "/routes", {})[1]["post"]
        self.assertIn("/api/diagnose", routes)
        self.assertIn("/api/dispatch", routes)
        self.assertEqual(respond(self.work, "POST", "/api/nope", {})[0], 404)

    def test_status_reports_mixed_generations_and_active_scope(self):
        self.mixed_event()
        status = self.send("status")
        self.assertEqual(status["revisions"]["north"],
                         {"primary": 2, "clamp": 2})
        self.assertEqual(status["revisions"]["south"],
                         {"primary": 2, "clamp": None})
        self.assertEqual(status["active"]["scope"], "uniform")

    def test_inventory_is_persistent_and_source_specific(self):
        self.mixed_event()
        inventory = self.send("inventory")
        self.assertEqual(inventory["north"]["clamp"], [2])
        self.assertEqual(inventory["south"]["clamp"], [])

    def test_expected_ledger_conflict_is_reported(self):
        self.baseline()
        with self.assertRaisesRegex(Conflict, "changed"):
            self.work.execute("baseline", {
                "source": "primary", "measurement_generation": 1,
                "generation": 0})

    def test_same_generation_cannot_replace_stored_samples(self):
        self.send("configure", config=config_record())
        self.send("upload", receipt=receipt("north"))
        with self.assertRaisesRegex(ValueError, "different samples"):
            self.send("upload", receipt=receipt(
                "north", pressure=110))

    def test_stable_baseline_dispatch_returns_release_orders(self):
        base = self.baseline()
        diagnosis = self.send(
            "diagnose", event_generation=1, baseline=base["digest"])
        orders = self.send(
            "dispatch", request="stable-release",
            diagnosis=diagnosis["digest"])
        kinds = {
            row[0]["kind"]
            for row in orders["zones"].values()
        }
        self.assertEqual(kinds, {"release"})
