"""Deterministic robust ordering statistics for cooling-loop samples."""

from flowguard.baseline.contracts import Baseline, ZoneProfile


def adjusted_capacity(flow, pressure):
    if flow <= 0 or pressure <= 0:
        raise ValueError("flow and pressure must be positive")
    return (flow * flow * 1000000) // pressure


def median(values):
    ordered = sorted(values)
    if not ordered:
        raise ValueError("median requires at least one value")
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) // 2


def quantile(values, numerator, denominator):
    ordered = sorted(values)
    if not ordered:
        raise ValueError("quantile requires at least one value")
    index = ((len(ordered) - 1) * numerator) // denominator
    return ordered[index]


def capacity_values(receipt):
    return [
        adjusted_capacity(row["flow"], row["pressure"])
        for row in receipt["rows"]
    ]


def profile_from_receipt(receipt):
    values = capacity_values(receipt)
    return ZoneProfile(
        zone=receipt["zone"],
        source=receipt["source"],
        generation=receipt["generation"],
        header_generation=receipt["header_generation"],
        samples=len(values),
        center=median(values),
        minimum=min(values),
        maximum=max(values),
        lower_band=quantile(values, 1, 4),
        upper_band=quantile(values, 3, 4),
    )


def build_baseline(config, receipts, source, generation):
    selected = {}
    for receipt in receipts:
        if receipt["source"] == source and receipt["generation"] == generation:
            if receipt["zone"] in selected:
                raise ValueError("duplicate baseline receipt for one zone")
            selected[receipt["zone"]] = receipt
    missing = sorted(set(config["zones"]) - selected.keys())
    if missing:
        raise ValueError(f"baseline is missing zones: {', '.join(missing)}")
    profiles = {
        zone: profile_from_receipt(selected[zone])
        for zone in config["zones"]
    }
    return Baseline(
        config["loop"], config["header"], source, generation, profiles).as_record()


def profile_lookup(record, zone):
    if zone not in record["profiles"]:
        raise ValueError("baseline does not contain the requested zone")
    return record["profiles"][zone]


def relative_deviation(observed, expected):
    if type(observed) is not int or type(expected) is not int or expected <= 0:
        raise ValueError("deviation inputs must be positive integers")
    return ((observed - expected) * 10000) // expected


def robust_offset(before, after):
    return after - before


def capability_ratio(before, after):
    if before <= 0:
        raise ValueError("baseline capability must be positive")
    return after * 10000 // before


def profile_delta(before, after):
    return {
        "center": after.center - before.center,
        "spread": after.spread - before.spread,
        "minimum": after.minimum - before.minimum,
        "maximum": after.maximum - before.maximum,
    }
