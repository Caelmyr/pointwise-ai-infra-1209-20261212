"""Public work-order operations."""

from flowguard.dispatch.orders import (active_zones, adopted_dispatch,
                                       create_order, create_scope,
                                       group_orders,
                                       header_release_scope, order_summary,
                                       request_orders, require_current,
                                       supersede_orders, uniform_dispatch)


def dispatch(bundle, diagnosis, request):
    return adopted_dispatch(bundle, diagnosis, request)


def adopted(bundle, diagnosis, request, policy=None):
    return adopted_dispatch(bundle, diagnosis, request, policy)


def header_scope(bundle):
    return header_release_scope(bundle)


def scope(bundle, diagnosis, zones, kind, status, request, policy="uniform"):
    return create_scope(bundle, diagnosis, zones, kind, status, request,
                        policy)


def one(bundle, diagnosis, zone, kind, status, request, policy="uniform"):
    return create_order(bundle, diagnosis, zone, kind, status, request,
                        policy)


def verify(order, bundle, diagnosis):
    return require_current(order, bundle, diagnosis)


def supersede(orders, new_orders, zones):
    return supersede_orders(orders, new_orders, zones)


def summary(record):
    return order_summary(record)


def grouped(records):
    return group_orders(records)


def active(records):
    return active_zones(records)


def by_request(records, request):
    return request_orders(records, request)
