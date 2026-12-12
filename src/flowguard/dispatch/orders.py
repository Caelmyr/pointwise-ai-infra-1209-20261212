"""Create and reconcile zoned flow-diversion work orders."""

from flowguard.dispatch.contracts import WorkOrder
from flowguard.evidence.contracts import EvidenceBundle
from flowguard.intake.contracts import digest, key


def ticket_for(bundle, zone, kind):
    return "WG-" + digest({
        "loop": bundle["loop"],
        "zone": zone,
        "kind": kind,
        "evidence": bundle["digest"],
    })[:16]


def create_order(bundle_record, diagnosis_record, zone, kind, status,
                 request):
    bundle = EvidenceBundle.from_record(bundle_record)
    if zone not in bundle.direct_zones + bundle.uncertain_zones + bundle.confirmed_zones:
        raise ValueError("work order names a zone outside the evidence bundle")
    if kind not in {"flow-diversion", "release"}:
        raise ValueError("unknown work-order kind")
    if status not in {"active", "cancelled"}:
        raise ValueError("unknown work-order status")
    order = WorkOrder(
        ticket=ticket_for(bundle_record, zone, kind),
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
    )
    return order.as_record()


def create_scope(bundle_record, diagnosis_record, zones, kind, status,
                 request):
    if not zones:
        raise ValueError("work-order scope must contain at least one zone")
    return {
        zone: create_order(
            bundle_record, diagnosis_record, zone, kind, status, request)
        for zone in zones
    }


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


def require_current(order_record, bundle_record, diagnosis_record):
    order = WorkOrder.from_record(order_record)
    bundle = EvidenceBundle.from_record(bundle_record)
    if order.evidence != bundle_record["digest"]:
        raise ValueError("work order is bound to another evidence bundle")
    if order.diagnosis != diagnosis_record["digest"]:
        raise ValueError("work order is bound to another diagnosis")
    if order.header_generation != bundle.header_generation:
        raise ValueError("work order uses another pump-header generation")
    return order


def order_summary(record):
    order = WorkOrder.from_record(record)
    return {
        "ticket": order.ticket,
        "zone": order.zone,
        "kind": order.kind,
        "status": order.status,
        "evidence": order.evidence,
        "header_generation": order.header_generation,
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
