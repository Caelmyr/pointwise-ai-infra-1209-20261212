import unittest

from tests.kit import WorkbenchTest, config_record, receipt
from flowguard.dispatch.service import adopted
from flowguard.policy import ADOPTION_POLICY


class TestMixedEvidence(WorkbenchTest):
    """Acceptance coverage for the fixed header-release adoption policy."""

    def mixed(self):
        base, initial, orders, mixed = self.mixed_event()
        return base, initial, orders, mixed

    def test_workbench_state_names_policy_scope_and_generations(self):
        _, _, _, mixed = self.mixed()
        result = self.send(
            "dispatch", request="post-clamp", diagnosis=mixed["digest"])
        self.assertEqual(result["policy"], ADOPTION_POLICY)
        self.assertEqual(result["header_generation"], 2)
        self.assertEqual(result["measurement_generation"], 2)
        self.assertEqual(result["covered_zones"], ["north", "south"])
        self.assertEqual(result["retained_zones"], [])
        for order in result["zones"].values():
            self.assertEqual(order[0]["evidence"], mixed["evidence"])
            self.assertEqual(order[0]["policy"], ADOPTION_POLICY)
            self.assertEqual(order[0]["header_generation"], 2)
            self.assertEqual(order[0]["measurement_generation"], 2)

    def test_both_prior_orders_cancelled_and_point_at_replacements(self):
        _, _, initial, mixed = self.mixed()
        self.send("dispatch", request="post-clamp", diagnosis=mixed["digest"])
        state = self.work.ledger.state()
        old_tickets = {
            row["ticket"] for row in initial["zones"]["north"]
            + initial["zones"]["south"]
        }
        new_tickets = {
            row["ticket"] for rows in self.send(
                "orders", request="post-clamp")["orders"].values()
            for row in rows
        }
        self.assertTrue(old_tickets <= set(state.orders))
        for ticket in old_tickets:
            record = state.orders[ticket]
            self.assertEqual(record["status"], "cancelled")
            self.assertIn(record["superseded_by"], new_tickets)
        self.assertEqual(len(new_tickets), 2)

    def test_unreviewed_zone_keeps_a_recheck_obligation(self):
        _, _, _, mixed = self.mixed()
        result = self.send(
            "dispatch", request="post-clamp", diagnosis=mixed["digest"])
        self.assertEqual(
            [(row["zone"], row["status"]) for row in result["obligations"]],
            [("south", "open")])
        status = self.send("status")
        self.assertEqual(status["active"]["obligations"], ["south"])
        self.assertEqual(status["obligations"][0]["zone"], "south")
        self.assertEqual(
            status["obligations"][0]["measurement_generation"], 2)

    def test_obligation_clears_only_after_independent_recheck(self):
        base, _, _, mixed = self.mixed()
        self.send("dispatch", request="post-clamp", diagnosis=mixed["digest"])
        # A new primary-only generation must not satisfy the south obligation.
        for zone in ("north", "south"):
            self.send("upload", receipt=receipt(
                zone, generation=3, header_generation=2,
                pressure=125, flow=1000))
        only_primary = self.send(
            "diagnose", event_generation=3, baseline=base["digest"])
        self.send("dispatch", request="primary-only",
                  diagnosis=only_primary["digest"])
        self.assertEqual(
            [row["zone"] for row in self.send("status")["obligations"]],
            ["south"])
        # Each zone's own independent reference satisfies the obligation.
        for zone in ("north", "south"):
            self.send("upload", receipt=receipt(
                zone, source="clamp", generation=3, header_generation=2,
                pressure=100, flow=1000))
        rechecked = self.send(
            "diagnose", event_generation=3, baseline=base["digest"])
        self.send("dispatch", request="recheck",
                  diagnosis=rechecked["digest"])
        self.assertEqual(self.send("status")["obligations"], [])

    def test_restart_reads_back_identical_order_state(self):
        _, _, _, mixed = self.mixed()
        result = self.send(
            "dispatch", request="post-clamp", diagnosis=mixed["digest"])
        restarted = self.work.__class__(self.path)
        stored = restarted.execute("orders", {})["orders"]
        for zone, rows in result["zones"].items():
            self.assertIn(rows[0], stored[zone])
        self.assertEqual(
            restarted.execute("status", {})["active"]["covered_zones"],
            ["north", "south"])
        self.assertEqual(
            restarted.execute("status", {})["active"]["orders"],
            result["orders"])

    def test_policy_consequence_is_persisted_not_request_selected(self):
        _, _, _, mixed = self.mixed()
        self.send("dispatch", request="post-clamp", diagnosis=mixed["digest"])
        status = self.send("status")
        self.assertEqual(status["adoption_policy"], ADOPTION_POLICY)
        self.assertEqual(status["active"]["policy"], ADOPTION_POLICY)

    def test_split_scope_cannot_be_requested_through_dispatch(self):
        _, _, _, mixed = self.mixed()
        with self.assertRaisesRegex(ValueError, "unexpected fields"):
            self.send("dispatch", request="post-clamp",
                      diagnosis=mixed["digest"], scope="zone-partition")

    def test_stale_diagnosis_handle_cannot_claim_work_orders(self):
        base, _, _, mixed = self.mixed()
        # A later independent recheck makes the mixed diagnosis stale.
        self.send("upload", receipt=receipt(
            "south", source="clamp", generation=2, header_generation=2,
            pressure=100, flow=1000))
        with self.assertRaisesRegex(ValueError, "stale"):
            self.send("dispatch", request="post-clamp",
                      diagnosis=mixed["digest"])
        self.assertEqual(self.send("orders")["active_zones"],
                         ["north", "south"])
        fresh = self.send(
            "diagnose", event_generation=2, baseline=base["digest"])
        self.assertEqual(fresh["digest"] != mixed["digest"], True)
        self.send("dispatch", request="post-clamp",
                  diagnosis=fresh["digest"])
        self.assertEqual(self.send("orders")["active_zones"], [])

    def test_failed_dispatch_is_whole_transaction_rollback(self):
        base, _, _, mixed = self.mixed()
        before = self.send("orders")
        generation = self.send("status")["generation"]
        with self.assertRaises(ValueError):
            self.send("dispatch", request="post-clamp",
                      diagnosis=mixed["digest"], extra=True)
        self.assertEqual(self.send("orders"), before)
        self.assertEqual(self.send("status")["generation"], generation)

    def test_header_generation_is_carried_into_every_new_order(self):
        _, _, _, mixed = self.mixed()
        result = self.send(
            "dispatch", request="post-clamp", diagnosis=mixed["digest"])
        state = self.work.ledger.state()
        for ticket in result["orders"]:
            self.assertEqual(state.orders[ticket]["header_generation"], 2)
            self.assertEqual(state.orders[ticket]["evidence"],
                             mixed["evidence"])


class TestPolicyGuards(unittest.TestCase):
    def test_header_release_refuses_confirmed_drift(self):
        from flowguard.dispatch.service import header_scope
        from flowguard.evidence.contracts import EvidenceBundle
        sealed = EvidenceBundle(
            "loop-alpha", "pump-west", "d", "b", 2, 2,
            ("north",), ("south",), ("east",),
            ("north", "south", "east"), True,
            {"primary:north": "p", "clamp:north": "c",
             "primary:south": "p", "primary:east": "p"}).as_record()
        with self.assertRaisesRegex(ValueError, "confirmed drift"):
            header_scope(sealed)

    def test_header_release_requires_common_bridge(self):
        from flowguard.dispatch.service import header_scope
        from flowguard.evidence.contracts import EvidenceBundle
        sealed = EvidenceBundle(
            "loop-alpha", "pump-west", "d", "b", 2, 2,
            ("north",), ("south",), (),
            ("north", "south"), False,
            {"primary:north": "p", "clamp:north": "c",
             "primary:south": "p"}).as_record()
        with self.assertRaisesRegex(ValueError, "falsified"):
            header_scope(sealed)

    def test_zone_partition_branch_is_not_built(self):
        from flowguard.dispatch.service import adopted
        from flowguard.evidence.contracts import EvidenceBundle
        sealed = EvidenceBundle(
            "loop-alpha", "pump-west", "d", "b", 2, 2,
            ("north",), ("south",), (), ("north", "south"), True,
            {"primary:north": "p", "clamp:north": "c",
             "primary:south": "p"}).as_record()
        with self.assertRaisesRegex(ValueError, "not built"):
            adopted(sealed, {"digest": "b"}, "req", policy="zone-partition")


class TestUniformChainRetained(WorkbenchTest):
    """The normal all-unresolved / all-stable chain must keep working."""

    def test_all_unresolved_event_still_creates_diversion_orders(self):
        _, diagnosis, orders = self.initial_event()
        self.assertEqual(
            [row[0]["kind"] for row in orders["zones"].values()],
            ["flow-diversion", "flow-diversion"])
        self.assertEqual(orders["policy"], "uniform")
        self.assertEqual(orders["obligations"], [])
        self.assertEqual(self.send("orders")["active_zones"],
                         ["north", "south"])

    def test_all_stable_event_releases_without_obligations(self):
        base = self.baseline()
        diagnosis = self.send(
            "diagnose", event_generation=1, baseline=base["digest"])
        orders = self.send(
            "dispatch", request="stable", diagnosis=diagnosis["digest"])
        self.assertEqual(orders["policy"], "uniform")
        self.assertEqual(
            [row[0]["kind"] for row in orders["zones"].values()],
            ["release", "release"])
        self.assertEqual(orders["obligations"], [])
