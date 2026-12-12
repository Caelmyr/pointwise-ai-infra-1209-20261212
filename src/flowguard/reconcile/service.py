"""Public scope reconciliation operations."""

from flowguard.reconcile.scope import (check_scope, direct_scope,
                                       compare_scopes,
                                       header_scope, outside_scope,
                                       obligation_zones,
                                       recheck_workload,
                                       requires_header_recheck,
                                       requires_zone_recheck,
                                       scope_balance, scope_summary,
                                       scope_evidence_sources)


def check(bundle, zones):
    return check_scope(bundle, zones)


def header(bundle):
    return header_scope(bundle)


def direct(bundle):
    return direct_scope(bundle)


def outside(bundle, zones):
    return outside_scope(bundle, zones)


def needs_header_recheck(bundle, zones):
    return requires_header_recheck(bundle, zones)


def needs_zone_recheck(bundle, zones):
    return requires_zone_recheck(bundle, zones)


def sources(bundle, zones):
    return scope_evidence_sources(bundle, zones)


def rechecks(bundle, zones):
    return recheck_workload(bundle, zones)


def summary(check):
    return scope_summary(check)


def compare(before, after):
    return compare_scopes(before, after)


def obligations(bundle, zones):
    return obligation_zones(bundle, zones)


def balance(bundle, zones):
    return scope_balance(bundle, zones)
