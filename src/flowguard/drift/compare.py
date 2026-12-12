"""Compare current cooling-zone capacity with a baseline profile."""

from flowguard.baseline.service import profile_from_receipt, relative_deviation
from flowguard.drift.contracts import Diagnosis, ZoneFinding


def select_zone_receipts(receipts, source, generation, zones, required=True):
    selected = {}
    for receipt in receipts:
        if receipt["source"] != source or receipt["generation"] != generation:
            continue
        zone = receipt["zone"]
        if zone in selected:
            raise ValueError("duplicate receipt for one zone and generation")
        selected[zone] = receipt
    missing = sorted(set(zones) - selected.keys())
    if required and missing:
        raise ValueError(f"generation {generation} is missing zones: {', '.join(missing)}")
    return selected


def _header_generation(receipts):
    values = {receipt["header_generation"] for receipt in receipts.values()}
    if len(values) != 1:
        raise ValueError("current evidence mixes pump-header generations")
    return values.pop()


def finding_for(zone, current, baseline_profile, tolerance, reference=None):
    current_profile = profile_from_receipt(current)
    primary_bps = relative_deviation(
        current_profile.center, baseline_profile["center"])
    alert = abs(primary_bps) > tolerance
    reference_value = None
    reference_bps = None
    if reference is not None:
        if reference["header_generation"] != current["header_generation"]:
            raise ValueError("reference evidence uses another header generation")
        reference_profile = profile_from_receipt(reference)
        reference_value = reference_profile.center
        reference_bps = relative_deviation(
            reference_value, baseline_profile["center"])
    if not alert:
        status = "stable"
    elif reference_bps is None:
        status = "unresolved"
    elif abs(reference_bps) > tolerance:
        status = "confirmed"
    else:
        status = "falsified"
    return ZoneFinding(
        zone, current_profile.center, primary_bps, alert,
        reference_value, reference_bps, status)


def diagnose(config, baseline, primary_receipts, clamp_receipts,
             generation):
    current = select_zone_receipts(
        primary_receipts, "primary", generation, config["zones"])
    header_generation = _header_generation(current)
    reference = select_zone_receipts(
        clamp_receipts, "clamp", generation, config["zones"], required=False)
    findings = {}
    for zone in config["zones"]:
        findings[zone] = finding_for(
            zone, current[zone], baseline["profiles"][zone],
            config["tolerance_bps"], reference.get(zone))
    alerts = {
        zone: finding.primary_bps
        for zone, finding in findings.items()
        if finding.alert
    }
    spread = max(alerts.values()) - min(alerts.values()) if alerts else 0
    common_group = tuple(sorted(alerts)) if len(alerts) >= 2 and spread <= 50 else ()
    falsified = any(finding.status == "falsified" for finding in findings.values())
    sources = {
        f"primary:{zone}": current[zone]["digest"]
        for zone in config["zones"]
    }
    for zone, receipt in reference.items():
        sources[f"clamp:{zone}"] = receipt["digest"]
    return Diagnosis(
        loop=config["loop"],
        header=config["header"],
        baseline=baseline["digest"],
        generation=generation,
        header_generation=header_generation,
        tolerance_bps=config["tolerance_bps"],
        findings=findings,
        common_group=common_group,
        common_offset_possible=bool(common_group) and falsified,
        sources=sources,
    ).as_record()


def status_counts(record):
    counts = {}
    for finding in record["findings"].values():
        counts[finding["status"]] = counts.get(finding["status"], 0) + 1
    return dict(sorted(counts.items()))


def zones_with_status(record, *statuses):
    wanted = set(statuses)
    return tuple(sorted(
        zone for zone, finding in record["findings"].items()
        if finding["status"] in wanted))


def max_alarm_bps(record):
    values = [
        abs(finding["primary_bps"])
        for finding in record["findings"].values()
        if finding["alert"]
    ]
    return max(values, default=0)
