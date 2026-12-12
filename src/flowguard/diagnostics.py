"""Cooling-loop demonstrations and configurable stress probes."""

import random
from pathlib import Path
from statistics import quantiles
from tempfile import TemporaryDirectory
from time import perf_counter
import tracemalloc

from flowguard.baseline.service import build
from flowguard.drift.service import evaluate
from flowguard.intake.service import configure, receive
from flowguard.workbench import Workbench


def loop_config():
    return {
        "loop": "loop-alpha",
        "header": "pump-west",
        "zones": ["north", "south"],
        "baseline_generation": 1,
        "tolerance_bps": 300,
    }


def sample_rows(zone, generation, pressure, flow, count=9, chunks=None):
    base = (0 if zone == "north" else 1000) + generation * 100
    rows = [
        {
            "sample": base + index,
            "elapsed": index * 100,
            "pressure": pressure,
            "flow": flow,
            "valve": 50,
        }
        for index in range(count)
    ]
    if chunks is not None:
        return chunks
    return [rows]


def receipt(zone, source, generation, header_generation,
            pressure, flow, count=9, chunks=None):
    return {
        "loop": "loop-alpha",
        "header": "pump-west",
        "zone": zone,
        "source": source,
        "generation": generation,
        "header_generation": header_generation,
        "chunks": sample_rows(
            zone, generation, pressure, flow, count=count, chunks=chunks),
    }


def demo(workbench):
    def send(action, **data):
        return workbench.execute(action, data)["result"]

    send("configure", config=loop_config())
    for zone in ("north", "south"):
        send("upload", receipt=receipt(zone, "primary", 1, 1, 100, 1000))
    base = send("baseline", source="primary", measurement_generation=1)
    for zone in ("north", "south"):
        send("upload", receipt=receipt(zone, "primary", 2, 2, 125, 1000))
    first = send("diagnose", event_generation=2, baseline=base["digest"])
    initial_orders = send(
        "dispatch", request="event-orders", diagnosis=first["digest"])
    send("upload", receipt=receipt("north", "clamp", 2, 2, 100, 1000))
    mixed = send("diagnose", event_generation=2, baseline=base["digest"])
    adopted = send(
        "dispatch", request="post-clamp", diagnosis=mixed["digest"])
    restarted = Workbench(workbench.ledger.storage.path)
    orders = restarted.execute("orders", {})
    status = restarted.execute("status", {})
    return {
        "baseline": base,
        "initial_diagnosis": first,
        "initial_orders": initial_orders,
        "mixed_diagnosis": mixed,
        "adopted_policy": adopted["policy"],
        "adopted_scope": adopted["covered_zones"],
        "adopted_orders": adopted["zones"],
        "cancelled_orders": adopted["cancelled_orders"],
        "obligations": adopted["obligations"],
        "restart_orders": orders,
        "restart_active": status["active"],
        "restart_obligations": status["obligations"],
    }


def isolated_demo():
    with TemporaryDirectory() as directory:
        return demo(Workbench(Path(directory) / "flowguard.db"))


def observation_chunks(rows):
    middle = len(rows) // 2
    return [rows[middle:], list(reversed(rows[:middle]))]


def fuzz(size, rounds, seed):
    rng = random.Random(seed)
    baseline_digest = None
    adoption = None
    for _ in range(rounds):
        with TemporaryDirectory() as directory:
            work = Workbench(Path(directory) / "fuzz.db")
            work.execute("configure", {"config": loop_config()})
            for zone in ("north", "south"):
                work.execute("upload", {"receipt": receipt(
                    zone, "primary", 1, 1, 100, 1000)})
            base = work.execute("baseline", {
                "source": "primary", "measurement_generation": 1,
            })["result"]
            for zone in ("north", "south"):
                rows = sample_rows(
                    zone, 2, 125, 1000, count=max(3, size // 2))[0]
                rng.shuffle(rows)
                chunks = []
                cursor = 0
                while cursor < len(rows):
                    width = rng.randrange(1, 17)
                    chunks.append(rows[cursor:cursor + width])
                    cursor += width
                work.execute("upload", {"receipt": receipt(
                    zone, "primary", 2, 2, 125, 1000,
                    chunks=chunks)})
            work.execute("upload", {"receipt": receipt(
                "north", "clamp", 2, 2, 100, 1000)})
            record = work.execute("diagnose", {
                "event_generation": 2, "baseline": base["digest"],
            })["result"]
            orders = work.execute("dispatch", {
                "request": "fuzz-mixed", "diagnosis": record["digest"],
            })["result"]
            adoption = {
                "policy": orders["policy"],
                "covered": orders["covered_zones"],
                "retained": orders["retained_zones"],
                "obligations": [row["zone"] for row in orders["obligations"]],
                "header_generation": orders["header_generation"],
                "measurement_generation": orders["measurement_generation"],
            }
        if baseline_digest is None:
            baseline_digest = record["digest"]
            expected_adoption = adoption
        if record["digest"] != baseline_digest:
            raise ValueError("sample grouping changed the drift diagnosis")
        if adoption != expected_adoption:
            raise ValueError("sample grouping changed the adopted work orders")
    return {"trials": rounds, "size": size, "seed": seed,
            "digest": baseline_digest, "adoption": adoption}


def bench(size, repeats):
    config = configure(loop_config())
    sample_count = max(3, size)
    timings = []
    tracemalloc.start()
    try:
        for _ in range(repeats):
            started = perf_counter()
            receipts = [
                receive(receipt(
                    zone, "primary", 1, 1, 100, 1000,
                    count=sample_count,
                    chunks=observation_chunks(sample_rows(
                        zone, 1, 100, 1000, count=sample_count)[0])),
                        config)
                for zone in ("north", "south")
            ]
            base = build(config, receipts, "primary", 1)
            current = list(receipts)
            current.extend(
                receive(receipt(
                    zone, "primary", 2, 2, 125, 1000,
                    count=sample_count),
                        config)
                for zone in ("north", "south")
            )
            current.append(receive(
                receipt("north", "clamp", 2, 2, 100, 1000,
                        count=sample_count), config))
            evaluate(config, base, current, current, 2)
            timings.append(perf_counter() - started)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    return {
        "zones": 2,
        "samples_per_zone": sample_count,
        "repeats": repeats,
        "diagnoses_per_second": repeats / sum(timings),
        "p95_seconds": quantiles(timings, n=20, method="inclusive")[18],
        "peak_bytes": peak,
        "requested_size": size,
    }
