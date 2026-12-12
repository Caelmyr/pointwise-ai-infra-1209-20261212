"""Public cooling-loop diagnosis operations."""

from flowguard.drift.compare import (diagnose, max_alarm_bps, status_counts,
                                     zones_with_status)
from flowguard.drift.contracts import Diagnosis


def evaluate(config, baseline, primary_receipts, clamp_receipts, generation):
    return diagnose(
        config, baseline, primary_receipts, clamp_receipts, generation)


def counts(record):
    return status_counts(record)


def zones(record, *statuses):
    return zones_with_status(record, *statuses)


def worst_bps(record):
    return max_alarm_bps(record)


def load(record):
    return Diagnosis.from_record(record)
