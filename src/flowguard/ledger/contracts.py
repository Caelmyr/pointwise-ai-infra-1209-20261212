"""Persistent flowguard state."""

from dataclasses import dataclass, field
import json
from flowguard.intake.contracts import canonical


class Conflict(ValueError):
    """A request acted on a stale ledger generation."""


@dataclass
class LedgerState:
    generation: int = 0
    configuration: dict | None = None
    receipts: dict = field(default_factory=dict)
    baselines: dict = field(default_factory=dict)
    diagnoses: dict = field(default_factory=dict)
    evidence: dict = field(default_factory=dict)
    orders: dict = field(default_factory=dict)
    requests: dict = field(default_factory=dict)
    active: dict = field(default_factory=dict)

    def content(self):
        return {
            "configuration": self.configuration,
            "receipts": self.receipts,
            "baselines": self.baselines,
            "diagnoses": self.diagnoses,
            "evidence": self.evidence,
            "orders": self.orders,
            "requests": self.requests,
            "active": self.active,
        }

    def encode(self):
        return canonical(self.content())

    @classmethod
    def from_storage(cls, generation, raw):
        return cls(generation, **json.loads(raw))

    def must_configure(self):
        if self.configuration is None:
            raise ValueError("configure a cooling loop before recording evidence")
        return self.configuration

    def latest_receipt(self, source, zone):
        candidates = [
            receipt for receipt in self.receipts.values()
            if receipt["source"] == source and receipt["zone"] == zone
        ]
        return max(
            candidates, key=lambda receipt: receipt["generation"], default=None)

    def receipt_history(self):
        return [
            {
                "key": name,
                "source": receipt["source"],
                "zone": receipt["zone"],
                "generation": receipt["generation"],
                "header_generation": receipt["header_generation"],
                "digest": receipt["digest"],
                "samples": len(receipt["rows"]),
            }
            for name, receipt in sorted(self.receipts.items())
        ]

    def active_orders(self):
        return [
            order for order in sorted(
                self.orders.values(), key=lambda row: row["ticket"])
            if order["status"] == "active"
        ]

    def active_binding(self):
        if not self.active:
            return None
        return {
            "request": self.active["request"],
            "scope": self.active["scope"],
            "evidence": self.active["evidence"],
            "diagnosis": self.active["diagnosis"],
            "orders": list(self.active["orders"]),
            "header_generation": self.active["header_generation"],
        }

    def describe(self):
        revisions = {}
        if self.configuration is not None:
            for zone in self.configuration["zones"]:
                primary = self.latest_receipt("primary", zone)
                clamp = self.latest_receipt("clamp", zone)
                revisions[zone] = {
                    "primary": None if primary is None else primary["generation"],
                    "clamp": None if clamp is None else clamp["generation"],
                }
        active = self.active_binding()
        return {
            "generation": self.generation,
            "loop": None if self.configuration is None else self.configuration["loop"],
            "revisions": revisions,
            "baselines": sorted(self.baselines),
            "diagnoses": sorted(self.diagnoses),
            "evidence": sorted(self.evidence),
            "orders": len(self.orders),
            "active_orders": len(self.active_orders()),
            "active": active,
            "requests": sorted(self.requests),
        }

    def integrity_check(self):
        problems = []
        for name, receipt in self.receipts.items():
            expected = f"{receipt['source']}:{receipt['zone']}:{receipt['generation']}"
            if name != expected:
                problems.append(f"receipt key mismatch: {name}")
        for diagnosis in self.diagnoses.values():
            if diagnosis["baseline"] not in self.baselines:
                problems.append(f"missing baseline for diagnosis {diagnosis['digest']}")
        for evidence in self.evidence.values():
            if evidence["diagnosis"] not in self.diagnoses:
                problems.append(f"missing diagnosis for evidence {evidence['digest']}")
        for order in self.orders.values():
            if order["evidence"] not in self.evidence:
                problems.append(f"missing evidence for order {order['ticket']}")
            if order["diagnosis"] not in self.diagnoses:
                problems.append(f"missing diagnosis for order {order['ticket']}")
        if self.active:
            for ticket in self.active["orders"]:
                if ticket not in self.orders:
                    problems.append(f"active order record missing: {ticket}")
        return {"healthy": not problems, "problems": problems}
