"""Public sample receipt operations."""

from flowguard.intake.normalize import (normalize_config, normalize_receipt,
                                       receipt_cycle_span, receipt_delta,
                                       receipt_inventory, receipt_key,
                                       receipt_sample_ids, receipt_summary)


def configure(raw):
    return normalize_config(raw)


def receive(raw, config):
    return normalize_receipt(raw, config)


def record_key(receipt):
    return receipt_key(receipt)


def summarize(receipt):
    return receipt_summary(receipt)


def inventory(receipts, config):
    return receipt_inventory(receipts, config)


def delta(previous, current):
    return receipt_delta(previous, current)


def sample_ids(receipt):
    return receipt_sample_ids(receipt)


def cycle_span(receipt):
    return receipt_cycle_span(receipt)
