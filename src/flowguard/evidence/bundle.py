"""Turn a diagnosis into scoped evidence without selecting a policy."""

from flowguard.drift.contracts import Diagnosis
from flowguard.evidence.contracts import EvidenceBundle


def direct_zones(diagnosis):
    return tuple(sorted(
        zone for zone, finding in diagnosis.findings.items()
        if finding.status in {"stable", "falsified", "confirmed"}))


def uncertain_zones(diagnosis):
    return tuple(sorted(
        zone for zone, finding in diagnosis.findings.items()
        if finding.status == "unresolved"))


def confirmed_zones(diagnosis):
    return tuple(sorted(
        zone for zone, finding in diagnosis.findings.items()
        if finding.status == "confirmed"))


def common_release_possible(diagnosis):
    if not diagnosis.common_offset_possible:
        return False
    if len(diagnosis.common_group) < 2:
        return False
    direct = set(direct_zones(diagnosis))
    return any(
        diagnosis.findings[zone].status == "falsified"
        for zone in diagnosis.common_group
        if zone in direct)


def source_handles(diagnosis):
    return {
        name: value
        for name, value in diagnosis.sources.items()
    }


def build_bundle(record):
    diagnosis = Diagnosis.from_record(record)
    direct = direct_zones(diagnosis)
    uncertain = uncertain_zones(diagnosis)
    confirmed = confirmed_zones(diagnosis)
    common_possible = common_release_possible(diagnosis)
    return EvidenceBundle(
        loop=diagnosis.loop,
        header=diagnosis.header,
        diagnosis=record["digest"],
        baseline=diagnosis.baseline,
        generation=diagnosis.generation,
        header_generation=diagnosis.header_generation,
        direct_zones=direct,
        uncertain_zones=uncertain,
        confirmed_zones=confirmed,
        common_group=diagnosis.common_group,
        common_release_possible=common_possible,
        sources=source_handles(diagnosis),
    ).as_record()


def require_current(bundle_record, diagnosis_record):
    bundle = EvidenceBundle.from_record(bundle_record)
    diagnosis = Diagnosis.from_record(diagnosis_record)
    if bundle.diagnosis != diagnosis_record["digest"]:
        raise ValueError("evidence bundle belongs to another diagnosis")
    if bundle.header_generation != diagnosis.header_generation:
        raise ValueError("evidence bundle uses another header generation")
    if bundle.baseline != diagnosis.baseline:
        raise ValueError("evidence bundle uses another baseline")
    return bundle


def policy_availability(bundle_record):
    bundle = EvidenceBundle.from_record(bundle_record)
    return {
        "header-release": bundle.common_release_possible,
        "zone-partition": bool(bundle.direct_zones),
    }


def unresolved_scope(bundle_record):
    bundle = EvidenceBundle.from_record(bundle_record)
    return {
        "header": list(bundle.common_group),
        "uncertain": list(bundle.uncertain_zones),
        "confirmed": list(bundle.confirmed_zones),
    }


def validate_bundle(bundle_record):
    bundle = EvidenceBundle.from_record(bundle_record)
    groups = {
        "direct": set(bundle.direct_zones),
        "uncertain": set(bundle.uncertain_zones),
        "confirmed": set(bundle.confirmed_zones),
    }
    pairs = list(groups.items())
    for index, (left_name, left) in enumerate(pairs):
        for right_name, right in pairs[index + 1:]:
            if left & right:
                raise ValueError(
                    f"evidence zones overlap between {left_name} and {right_name}")
    all_zones = set().union(*groups.values())
    if not set(bundle.common_group) <= all_zones:
        raise ValueError("common group contains an unknown zone")
    for zone in all_zones:
        if f"primary:{zone}" not in bundle.sources:
            raise ValueError(f"evidence is missing primary source for {zone}")
    for zone in groups["direct"]:
        if f"clamp:{zone}" not in bundle.sources:
            raise ValueError(f"direct evidence is missing clamp source for {zone}")
    return {
        "valid": True,
        "zones": sorted(all_zones),
        "counts": {name: len(values) for name, values in groups.items()},
        "sources": sorted(bundle.sources),
    }


def evidence_counts(bundle_record):
    bundle = EvidenceBundle.from_record(bundle_record)
    return {
        "direct": len(bundle.direct_zones),
        "uncertain": len(bundle.uncertain_zones),
        "confirmed": len(bundle.confirmed_zones),
        "common": len(bundle.common_group),
    }
