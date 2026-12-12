"""Cooling-loop operations shared by CLI and HTTP."""

from flowguard.baseline.service import build as build_baseline
from flowguard.dispatch.service import adopted as dispatch_orders
from flowguard.dispatch.service import grouped as grouped_orders
from flowguard.dispatch.service import supersede as supersede_orders
from flowguard.drift.service import evaluate
from flowguard.evidence.service import build as build_evidence
from flowguard.evidence.service import policies as policy_availability
from flowguard.intake.contracts import digest, integer, key, object_fields
from flowguard.intake.service import configure as configure_loop
from flowguard.intake.service import inventory, receive, record_key
from flowguard.ledger.service import Ledger
from flowguard.policy import ADOPTION_POLICY


def required(raw, *names, optional=()):
    object_fields(raw, set(names), {"generation", *optional})


def request_generation(raw):
    if "generation" not in raw:
        return None
    return integer(raw["generation"], "generation", 0, 2**53 - 1)


def configure(state, raw):
    required(raw, "config")
    candidate = configure_loop(raw["config"])
    if candidate == state.configuration:
        return {"loop": candidate["loop"], "status": "unchanged"}
    if state.configuration is not None:
        raise ValueError("one ledger serves exactly one cooling loop")
    state.configuration = candidate
    return {"loop": candidate["loop"], "status": "configured"}


def upload(state, raw):
    required(raw, "receipt")
    receipt = receive(raw["receipt"], state.must_configure())
    previous = state.latest_receipt(receipt["source"], receipt["zone"])
    if previous is not None:
        if receipt["generation"] == previous["generation"]:
            if receipt["digest"] != previous["digest"]:
                raise ValueError("same source generation carries different samples")
            receipt = previous
        elif receipt["generation"] < previous["generation"]:
            raise ValueError("receipt is older than the stored source generation")
    state.receipts[record_key(receipt)] = receipt
    return {
        "source": receipt["source"],
        "zone": receipt["zone"],
        "generation": receipt["generation"],
        "header_generation": receipt["header_generation"],
        "digest": receipt["digest"],
        "samples": len(receipt["rows"]),
    }


def baseline(state, raw):
    required(raw, "source", "measurement_generation")
    record = build_baseline(
        state.must_configure(), list(state.receipts.values()),
        raw["source"], raw["measurement_generation"])
    state.baselines[record["digest"]] = record
    return {
        "digest": record["digest"],
        "source": record["source"],
        "generation": record["generation"],
        "profiles": record["profiles"],
    }


def diagnosis(state, raw):
    required(raw, "event_generation", optional=("baseline",))
    candidates = list(state.baselines.values())
    if "baseline" in raw:
        candidates = [
            record for record in candidates
            if record["digest"] == raw["baseline"]
        ]
    if len(candidates) != 1:
        raise ValueError("diagnose requires exactly one selected baseline")
    record = evaluate(
        state.must_configure(), candidates[0],
        list(state.receipts.values()), list(state.receipts.values()),
        raw["event_generation"])
    state.diagnoses[record["digest"]] = record
    bundle = build_evidence(record)
    state.evidence[bundle["digest"]] = bundle
    return {
        "digest": record["digest"],
        "evidence": bundle["digest"],
        "common_group": record["common_group"],
        "common_offset_possible": record["common_offset_possible"],
        "findings": record["findings"],
        "policies": policy_availability(bundle),
        "adoption_policy": ADOPTION_POLICY,
    }


def current_diagnosis(state, record):
    """Refuse a diagnosis that no longer follows from stored evidence.

    The ledger keeps immutable receipts, so a diagnosis recorded before a
    later independent recheck is stale: its findings no longer match what
    the same baseline and receipts produce.  Work orders must bind to the
    handle that describes the current evidence and pump-header generation.
    """
    baseline = state.baselines.get(record["baseline"])
    if baseline is None:
        raise ValueError("diagnosis cites a baseline that is not stored")
    current_header = max(
        (receipt["header_generation"] for receipt in state.receipts.values()),
        default=record["header_generation"])
    if record["header_generation"] != current_header:
        raise ValueError("diagnosis uses a stale pump-header generation")
    reproduced = evaluate(
        state.must_configure(), baseline, list(state.receipts.values()),
        list(state.receipts.values()), record["generation"])
    if reproduced["digest"] != record["digest"]:
        raise ValueError("diagnosis is stale for the stored evidence")
    return reproduced


def dispatch(state, raw):
    required(raw, "request", "diagnosis")
    request = key(raw["request"], "request")
    fingerprint = digest({
        "diagnosis": raw["diagnosis"],
        "policy": ADOPTION_POLICY,
    })
    prior = state.requests.get(request)
    if prior is not None:
        if prior["fingerprint"] != fingerprint:
            raise ValueError("dispatch request was already used for another diagnosis")
        return prior["result"]
    diagnosis_record = state.diagnoses.get(raw["diagnosis"])
    if diagnosis_record is None:
        raise ValueError("unknown diagnosis")
    current_diagnosis(state, diagnosis_record)
    bundles = [
        bundle for bundle in state.evidence.values()
        if bundle["diagnosis"] == diagnosis_record["digest"]
    ]
    if len(bundles) != 1:
        raise ValueError("diagnosis has no unique evidence bundle")
    bundle = bundles[0]
    outcome = dispatch_orders(bundle, diagnosis_record, request)
    new_orders = outcome["orders"]
    cancelled = supersede_orders(
        state.orders, new_orders, outcome["covered_zones"])
    for ticket, order in new_orders.items():
        if ticket in state.orders and state.orders[ticket] != order:
            raise ValueError("work-order ticket already exists with other content")
        state.orders[ticket] = order

    obligations = {}
    for obligation in outcome["obligations"]:
        obligations[obligation["zone"]] = {
            "zone": obligation["zone"],
            "status": obligation["status"],
            "reason": obligation["reason"],
            "evidence": bundle["digest"],
            "diagnosis": diagnosis_record["digest"],
            "header_generation": obligation["header_generation"],
            "measurement_generation": obligation["measurement_generation"],
        }
    for zone, existing in state.obligations.items():
        if zone in obligations or existing["status"] != "open":
            continue
        if f"clamp:{zone}" in bundle["sources"]:
            existing["status"] = "satisfied"
            existing["satisfied_by"] = bundle["digest"]
    state.obligations.update(obligations)

    result = {
        "request": request,
        "policy": outcome["policy"],
        "scope": "uniform" if outcome["policy"] == "uniform" else "adopted",
        "evidence": bundle["digest"],
        "diagnosis": diagnosis_record["digest"],
        "baseline": bundle["baseline"],
        "header_generation": bundle["header_generation"],
        "measurement_generation": bundle["generation"],
        "covered_zones": list(outcome["covered_zones"]),
        "retained_zones": list(outcome["retained_zones"]),
        "orders": sorted(new_orders),
        "cancelled_orders": sorted(cancelled),
        "zones": grouped_orders(new_orders.values()),
        "obligations": [
            {
                "zone": record["zone"],
                "status": record["status"],
                "reason": record["reason"],
            }
            for record in sorted(
                obligations.values(), key=lambda row: row["zone"])
        ],
    }
    state.active = {
        "request": request,
        "policy": outcome["policy"],
        "scope": result["scope"],
        "evidence": bundle["digest"],
        "diagnosis": diagnosis_record["digest"],
        "orders": sorted(new_orders),
        "header_generation": bundle["header_generation"],
        "measurement_generation": bundle["generation"],
        "covered_zones": list(outcome["covered_zones"]),
        "retained_zones": list(outcome["retained_zones"]),
        "obligations": [record["zone"] for record in obligations.values()],
    }
    state.requests[request] = {"fingerprint": fingerprint, "result": result}
    return result


class Workbench:
    MUTATIONS = {
        "configure": configure,
        "upload": upload,
        "baseline": baseline,
        "diagnose": diagnosis,
        "dispatch": dispatch,
    }
    READS = {"status", "diagnosis", "evidence", "orders", "inventory",
             "history", "integrity"}

    def __init__(self, database):
        self.ledger = Ledger(database)

    def routes(self):
        return sorted([*self.MUTATIONS, *self.READS])

    def execute(self, action, data):
        if not isinstance(data, dict):
            raise ValueError("request payload must be an object")
        if action in self.MUTATIONS:
            return self.ledger.apply(
                action, lambda state: self.MUTATIONS[action](state, data),
                expected_generation=request_generation(data))
        state = self.ledger.state()
        if action == "status":
            object_fields(data, set())
            return state.describe()
        if action == "diagnosis":
            required(data, "diagnosis")
            record = state.diagnoses.get(data["diagnosis"])
            if record is None:
                raise ValueError("unknown diagnosis")
            return record
        if action == "evidence":
            required(data, "evidence")
            record = state.evidence.get(data["evidence"])
            if record is None:
                raise ValueError("unknown evidence bundle")
            return record
        if action == "orders":
            object_fields(data, set(), {"request"})
            records = list(state.orders.values())
            if "request" in data:
                records = [
                    record for record in records
                    if record["request"] == data["request"]
                ]
            active = [
                record for record in records if record["status"] == "active"
            ]
            return {
                "orders": grouped_orders(records),
                "active_zones": sorted({row["zone"] for row in active}),
                "active_orders": sorted(row["ticket"] for row in active),
                "policy": state.active.get("policy", ADOPTION_POLICY)
                if state.active else ADOPTION_POLICY,
                "header_generation": (
                    state.active.get("header_generation")
                    if state.active else None),
                "obligations": state.open_obligations(),
            }
        if action == "inventory":
            object_fields(data, set())
            return inventory(
                list(state.receipts.values()), state.must_configure())
        if action == "history":
            object_fields(data, set(), {"after", "limit"})
            return self.ledger.history(**data)
        if action == "integrity":
            object_fields(data, set())
            return state.integrity_check()
        raise ValueError(f"unknown operation: {action}")
