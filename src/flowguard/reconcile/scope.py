"""Validate a candidate release scope without choosing its business policy."""

from flowguard.evidence.contracts import EvidenceBundle
from flowguard.reconcile.contracts import ScopeCheck


def all_evidence_zones(bundle):
    return tuple(sorted(
        set(bundle.direct_zones)
        | set(bundle.uncertain_zones)
        | set(bundle.confirmed_zones)))


def check_scope(bundle_record, zones):
    bundle = EvidenceBundle.from_record(bundle_record)
    selected = tuple(sorted(set(zones)))
    known = set(all_evidence_zones(bundle))
    if not selected or not set(selected) <= known:
        raise ValueError("release scope must name evidence zones")
    direct = tuple(zone for zone in selected if zone in bundle.direct_zones)
    extrapolated = tuple(
        zone for zone in selected
        if zone in bundle.common_group and zone not in bundle.direct_zones)
    unresolved = tuple(
        zone for zone in selected if zone in bundle.uncertain_zones)
    recheck = tuple(sorted(set(unresolved) | set(extrapolated)))
    return ScopeCheck(
        bundle.loop,
        bundle.header,
        bundle_record["digest"],
        selected,
        direct,
        extrapolated,
        unresolved,
        recheck,
    ).as_record()


def header_scope(bundle_record):
    bundle = EvidenceBundle.from_record(bundle_record)
    return check_scope(bundle_record, all_evidence_zones(bundle))


def direct_scope(bundle_record):
    bundle = EvidenceBundle.from_record(bundle_record)
    return check_scope(bundle_record, bundle.direct_zones)


def outside_scope(bundle_record, zones):
    bundle = EvidenceBundle.from_record(bundle_record)
    return tuple(sorted(
        (set(bundle.uncertain_zones) | set(bundle.confirmed_zones))
        - set(zones)))


def requires_header_recheck(bundle_record, zones):
    check = check_scope(bundle_record, zones)
    return bool(check["extrapolated_zones"])


def requires_zone_recheck(bundle_record, zones):
    return bool(recheck_workload(bundle_record, zones)["zones"])


def scope_evidence_sources(bundle_record, zones):
    bundle = EvidenceBundle.from_record(bundle_record)
    check = check_scope(bundle_record, zones)
    names = []
    for zone in check["selected_zones"]:
        names.append(f"primary:{zone}")
        if zone in check["direct_zones"]:
            names.append(f"clamp:{zone}")
    missing = [name for name in names if name not in bundle.sources]
    if missing:
        raise ValueError(f"scope is missing source evidence: {', '.join(missing)}")
    return {name: bundle.sources[name] for name in sorted(names)}


def recheck_workload(bundle_record, zones):
    bundle = EvidenceBundle.from_record(bundle_record)
    check = check_scope(bundle_record, zones)
    selected = set(check["selected_zones"])
    outside_blocked = (
        set(bundle.uncertain_zones) | set(bundle.confirmed_zones)) - selected
    pending = sorted(set(check["needs_recheck"]) | outside_blocked)
    return {
        "zones": tuple(pending),
        "count": len(pending),
        "header_generation": bundle.header_generation,
    }


def scope_summary(check_record):
    required = (
        "selected_zones", "direct_zones", "extrapolated_zones",
        "unresolved_zones", "needs_recheck")
    return {
        "evidence": check_record["evidence"],
        "selected": len(check_record["selected_zones"]),
        **{name: len(check_record[name]) for name in required[1:]},
        "contains_extrapolation": bool(check_record["extrapolated_zones"]),
    }


def compare_scopes(before, after):
    if before["evidence"] != after["evidence"]:
        raise ValueError("scope comparison requires one evidence bundle")
    old = set(before["selected_zones"])
    new = set(after["selected_zones"])
    return {
        "evidence": before["evidence"],
        "added": sorted(new - old),
        "removed": sorted(old - new),
        "unchanged": sorted(old & new),
    }


def obligation_zones(bundle_record, zones):
    bundle = EvidenceBundle.from_record(bundle_record)
    selected = set(zones)
    obligations = []
    for zone in bundle.uncertain_zones:
        obligations.append({
            "zone": zone,
            "reason": "no independent reference",
            "released": zone in selected,
        })
    for zone in bundle.common_group:
        if zone not in bundle.direct_zones:
            obligations.append({
                "zone": zone,
                "reason": "common evidence extrapolated",
                "released": zone in selected,
            })
    return obligations


def scope_balance(bundle_record, zones):
    check = check_scope(bundle_record, zones)
    bundle = EvidenceBundle.from_record(bundle_record)
    all_zones = set(all_evidence_zones(bundle))
    selected = set(check["selected_zones"])
    return {
        "selected": sorted(selected),
        "outside": sorted(all_zones - selected),
        "direct": list(check["direct_zones"]),
        "extrapolated": list(check["extrapolated_zones"]),
    }
