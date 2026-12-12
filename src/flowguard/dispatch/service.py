"""Public work-order operations."""

from flowguard.dispatch.orders import (active_zones, create_order,
                                       create_scope, group_orders,
                                       order_summary, request_orders,
                                       require_current, uniform_dispatch)


def dispatch(bundle, diagnosis, request):
    return uniform_dispatch(bundle, diagnosis, request)


def scope(bundle, diagnosis, zones, kind, status, request):
    return create_scope(bundle, diagnosis, zones, kind, status, request)


def one(bundle, diagnosis, zone, kind, status, request):
    return create_order(bundle, diagnosis, zone, kind, status, request)


def verify(order, bundle, diagnosis):
    return require_current(order, bundle, diagnosis)


def summary(record):
    return order_summary(record)


def grouped(records):
    return group_orders(records)


def active(records):
    return active_zones(records)


def by_request(records, request):
    return request_orders(records, request)
