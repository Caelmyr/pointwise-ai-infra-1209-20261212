import unittest

from tests.kit import WorkbenchTest, config_record
from flowguard.ledger.contracts import Conflict
from flowguard.ledger.service import Ledger


class TestLedger(WorkbenchTest):
    def test_configuration_survives_new_connection(self):
        self.send("configure", config=config_record())
        self.assertEqual(Ledger(self.path).describe()["loop"], "loop-alpha")

    def test_noop_build_keeps_generation(self):
        result = self.work.ledger.apply("inspect", lambda state: {"ok": True})
        self.assertEqual(result["generation"], 0)
        self.assertEqual(self.work.execute("history", {}), [])

    def test_stale_generation_is_refused(self):
        self.send("configure", config=config_record())
        with self.assertRaisesRegex(Conflict, "changed"):
            self.work.execute("configure", {
                "config": config_record(), "generation": 0})

    def test_exception_rolls_back_state(self):
        def broken(state):
            state.configuration = {"loop": "partial"}
            raise ValueError("interrupted")
        with self.assertRaisesRegex(ValueError, "interrupted"):
            self.work.ledger.apply("broken", broken)
        self.assertIsNone(self.work.ledger.state().configuration)

    def test_history_records_committed_actions(self):
        self.send("configure", config=config_record())
        history = self.send("history")
        self.assertEqual([(row["generation"], row["action"]) for row in history],
                         [(1, "configure")])

    def test_integrity_checks_evidence_links(self):
        self.initial_event()
        self.assertTrue(self.send("integrity")["healthy"])
