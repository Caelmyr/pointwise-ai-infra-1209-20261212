"""Ledger transaction facade."""

import json
from flowguard.intake.contracts import integer
from flowguard.ledger.storage import Storage


class Ledger:
    def __init__(self, path):
        self.storage = Storage(path)

    def state(self):
        return self.storage.read()

    def describe(self):
        return self.state().describe()

    def apply(self, action, build, expected_generation=None):
        return self.storage.change(action, build, expected_generation)

    def history(self, after=0, limit=100):
        integer(after, "after", 0, 2**53 - 1)
        integer(limit, "limit", 1, 100)
        with self.storage.open() as db:
            rows = db.execute(
                "SELECT generation,action,result FROM journal WHERE generation>? "
                "ORDER BY generation LIMIT ?", (after, limit)).fetchall()
        return [
            {"generation": generation, "action": action,
             "result": json.loads(result)}
            for generation, action, result in rows
        ]
