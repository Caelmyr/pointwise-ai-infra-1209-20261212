"""Public baseline profile operations."""

from flowguard.baseline.robust import (adjusted_capacity, build_baseline,
                                       capability_ratio, median,
                                       profile_delta, profile_from_receipt,
                                       profile_lookup, relative_deviation,
                                       robust_offset)
from flowguard.baseline.contracts import ZoneProfile


def capacity(flow, pressure):
    return adjusted_capacity(flow, pressure)


def center(values):
    return median(values)


def profile(receipt):
    return profile_from_receipt(receipt).as_record()


def build(config, receipts, source, generation):
    return build_baseline(config, receipts, source, generation)


def profile_for(record, zone):
    return profile_lookup(record, zone)


def deviation(observed, expected):
    return relative_deviation(observed, expected)


def comparison(before, after):
    return profile_delta(
        ZoneProfile.from_record(before), ZoneProfile.from_record(after))


def ratio(before, after):
    return capability_ratio(before, after)


def offset(before, after):
    return robust_offset(before, after)


def center_delta(before, after):
    return after - before


def within_tolerance(observed, expected, tolerance_bps):
    return abs(relative_deviation(observed, expected)) <= tolerance_bps
