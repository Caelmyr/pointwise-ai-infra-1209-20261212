"""Public evidence bundle operations."""

from flowguard.evidence.bundle import (build_bundle, evidence_counts,
                                       policy_availability, require_current,
                                       unresolved_scope, validate_bundle)
from flowguard.evidence.contracts import EvidenceBundle


def build(diagnosis):
    return build_bundle(diagnosis)


def verify(bundle, diagnosis):
    return require_current(bundle, diagnosis)


def policies(bundle):
    return policy_availability(bundle)


def scope(bundle):
    return unresolved_scope(bundle)


def load(record):
    return EvidenceBundle.from_record(record)


def audit(bundle):
    return validate_bundle(bundle)


def counts(bundle):
    return evidence_counts(bundle)
