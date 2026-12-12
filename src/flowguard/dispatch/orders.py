"""Create and reconcile zoned flow-diversion work orders.

Mixed evidence (at least one independently falsified zone next to an
unreviewed zone) is resolved by the build's fixed adoption policy.  The
policy is not a request option: every caller of ``adopted_dispatch`` gets
``ADOPTION_POLICY``.
"""

from flowguard.dispatch.contracts import WorkOrder
from flowguard.evidence.contracts import EvidenceBundle
from flowguard.intake.contracts import digest, key
from flowguard.policy import ADOPTION_POLICY, ADOPTION_POLICIES


def ticket_for(bundle, zone, kind, request):
    return "WG-" + digest({
        "loop": bundle["loop"],
        "zone": zone,
        "kind": kind,
        "evidence": bundle["digest"],
        "request": request,
    })[:16]


def create_order(bundle_record, diagnosis_record, zone, kind, status,
                 request, policy="uniform"):
    bundle = EvidenceBundle.from_record(bundle_record)
    if zone not in bundle.direct_zones + bundle.uncertain_zones + bundle.confirmed_zones:
        raise ValueError("work order names a zone outside the evidence bundle")
    if kind not in {"flow-diversion", "release"}:
        raise ValueError("unknown work-order kind")
    if status not in {"active", "cancelled"}:
        raise ValueError("unknown work-order status")
    order = WorkOrder(
        ticket=ticket_for(bundle_record, zone, kind, request),
        request=key(request, "request"),
        loop=bundle.loop,
        header=bundle.header,
        zone=zone,
        kind=kind,
        status=status,
        evidence=bundle_record["digest"],
        diagnosis=diagnosis_record["digest"],
        header_generation=bundle.header_generation,
        sources=bundle.sources,
        policy=policy,
        measurement_generation=bundle.generation,
    )
    return order.as_record()


def create_scope(bundle_record, diagnosis_record, zones, kind, status,
                 request, policy="uniform"):
    if not zones:
        raise ValueError("work-order scope must contain at least one zone")
    return {
        zone: create_order(
            bundle_record, diagnosis_record, zone, kind, status, request,
            policy)
        for zone in zones
    }


def _all_zones(bundle):
    return tuple(sorted(
        set(bundle.direct_zones)
        | set(bundle.uncertain_zones)
        | set(bundle.confirmed_zones)))


def uniform_dispatch(bundle_record, diagnosis_record, request):
    bundle = EvidenceBundle.from_record(bundle_record)
    uncertain = set(bundle.uncertain_zones)
    confirmed = set(bundle.confirmed_zones)
    direct = set(bundle.direct_zones)
    all_zones = direct | uncertain | confirmed
    if uncertain or confirmed:
        affected = sorted(uncertain | confirmed)
        if set(affected) != all_zones:
            raise ValueError("mixed zone resolution requires an adoption policy")
        return create_scope(
            bundle_record, diagnosis_record, affected,
            "flow-diversion", "active", request)
    return create_scope(
        bundle_record, diagnosis_record, sorted(all_zones),
        "release", "cancelled", request)


def header_release_scope(bundle_record):
    """Return the zone scope for the header-release policy or refuse.

    The policy may release the whole loop only when the common-offset group
    covers every unreviewed zone and no zone carries confirmed physical
    drift.  A zone released this way keeps an independent-recheck
    obligation.
    """
    bundle = EvidenceBundle.from_record(bundle_record)
    uncertain = set(bundle.uncertain_zones)
    confirmed = set(bundle.confirmed_zones)
    common = set(bundle.common_group)
    if confirmed:
        raise ValueError(
            "header-release cannot release a zone with confirmed drift")
    if not bundle.common_release_possible:
        raise ValueError(
            "header-release requires a falsified common-offset bridge")
    if not uncertain:
        raise ValueError("header-release applies only to unreviewed zones")
    if not uncertain <= common:
        raise ValueError(
            "header-release cannot cover unreviewed zones outside the "
            "common-offset group")
    released = _all_zones(bundle)
    obligations = tuple(sorted(
        zone for zone in uncertain
        if zone not in bundle.direct_zones))
    return released, obligations


def adopted_dispatch(bundle_record, diagnosis_record, request,
                     policy=None):
    """Dispatch one evidence bundle under this build's adoption policy."""
    chosen = ADOPTION_POLICY if policy is None else policy
    if chosen not in ADOPTION_POLICIES:
        raise ValueError("unknown adoption policy")
    bundle = EvidenceBundle.from_record(bundle_record)
    uncertain = set(bundle.uncertain_zones)
    confirmed = set(bundle.confirmed_zones)
    direct = set(bundle.direct_zones)
    all_zones = direct | uncertain | confirmed
    mixed = bool(uncertain or confirmed) and (
        uncertain | confirmed) != all_zones
    if not mixed:
        orders = uniform_dispatch(bundle_record, diagnosis_record, request)
        scope = "uniform"
        released = tuple(sorted(all_zones))
        retained = ()
        obligations = ()
    elif chosen == "header-release":
        released, obligations = header_release_scope(bundle_record)
        orders = create_scope(
            bundle_record, diagnosis_record, released,
            "release", "cancelled", request, chosen)
        scope = chosen
        retained = tuple(sorted(set(all_zones) - set(released)))
    else:
        raise ValueError(
            "zone-partition policy is not built into this workbench")
    return {
        "policy": scope,
        "orders": {record["ticket"]: record for record in orders.values()},
        "covered_zones": tuple(sorted(released)),
        "retained_zones": retained,
        "obligations": [
            {
                "zone": zone,
                "status": "open",
                "reason": "released by common header evidence; "
                          "independent recheck outstanding",
                "header_generation": bundle.header_generation,
                "measurement_generation": bundle.generation,
            }
            for zone in obligations
        ],
    }


def supersede_orders(existing, new_orders, zones):
    """Cancel active orders in ``zones`` that the new scope replaces.

    Mutates ``existing`` and returns the cancelled tickets.  Every cancelled
    record is re-sealed so its checksum matches its new status.
    """
    covered = set(zones)
    replacements = {
        order["zone"]: order["ticket"] for order in new_orders.values()
    }
    cancelled = []
    for ticket in sorted(existing):
        record = existing[ticket]
        if record["status"] != "active" or record["zone"] not in covered:
            continue
        order = WorkOrder.from_record(record)
        existing[ticket] = WorkOrder(
            ticket=order.ticket,
            request=order.request,
            loop=order.loop,
            header=order.header,
            zone=order.zone,
            kind=order.kind,
            status="cancelled",
            evidence=order.evidence,
            diagnosis=order.diagnosis,
            header_generation=order.header_generation,
            sources=order.sources,
            policy=order.policy,
            measurement_generation=order.measurement_generation,
            superseded_by=replacements.get(order.zone),
        ).as_record()
        cancelled.append(ticket)
    return cancelled


def require_current(order_record, bundle_record, diagnosis_record):
    order = WorkOrder.from_record(order_record)
    bundle = EvidenceBundle.from_record(bundle_record)
    if order.evidence != bundle_record["digest"]:
        raise ValueError("work order is bound to another evidence bundle")
    if order.diagnosis != diagnosis_record["digest"]:
        raise ValueError("work order is bound to another diagnosis")
    if order.header_generation != bundle.header_generation:
        raise ValueError("work order uses another pump-header generation")
    if order.measurement_generation != bundle.generation:
        raise ValueError("work order uses another measurement generation")
    return order


def order_summary(record):
    order = WorkOrder.from_record(record)
    return {
        "ticket": order.ticket,
        "zone": order.zone,
        "kind": order.kind,
        "status": order.status,
        "policy": order.policy,
        "evidence": order.evidence,
        "diagnosis": order.diagnosis,
        "header_generation": order.header_generation,
        "measurement_generation": order.measurement_generation,
        "superseded_by": order.superseded_by,
    }


def group_orders(records):
    grouped = {}
    for record in records:
        order = WorkOrder.from_record(record)
        grouped.setdefault(order.zone, []).append(order_summary(record))
    return {
        zone: sorted(rows, key=lambda row: row["ticket"])
        for zone, rows in sorted(grouped.items())
    }


def active_zones(records):
    return tuple(sorted({
        WorkOrder.from_record(record).zone
        for record in records
        if WorkOrder.from_record(record).status == "active"
    }))


def request_orders(orders, request):
    return {
        zone: record
        for zone, record in orders.items()
        if record["request"] == request
    }
