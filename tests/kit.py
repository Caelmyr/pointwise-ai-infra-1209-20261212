from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from flowguard.workbench import Workbench


def config_record():
    return {
        "loop": "loop-alpha",
        "header": "pump-west",
        "zones": ["north", "south"],
        "baseline_generation": 1,
        "tolerance_bps": 300,
    }


def rows(zone, generation, pressure=100, flow=1000, count=9):
    base = (0 if zone == "north" else 1000) + generation * 100
    return [
        {
            "sample": base + index,
            "elapsed": index * 100,
            "pressure": pressure,
            "flow": flow,
            "valve": 50,
        }
        for index in range(count)
    ]


def receipt(zone, source="primary", generation=1, header_generation=1,
            pressure=100, flow=1000, chunks=None):
    return {
        "loop": "loop-alpha",
        "header": "pump-west",
        "zone": zone,
        "source": source,
        "generation": generation,
        "header_generation": header_generation,
        "chunks": chunks if chunks is not None else [
            rows(zone, generation, pressure, flow)],
    }


class WorkbenchTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "flowguard.db"
        self.work = Workbench(self.path)

    def send(self, action, **data):
        result = self.work.execute(action, data)
        return result.get("result", result) if isinstance(result, dict) else result

    def baseline(self):
        self.send("configure", config=config_record())
        for zone in ("north", "south"):
            self.send("upload", receipt=receipt(zone))
        return self.send(
            "baseline", source="primary", measurement_generation=1)

    def initial_event(self):
        base = self.baseline()
        for zone in ("north", "south"):
            self.send("upload", receipt=receipt(
                zone, generation=2, header_generation=2,
                pressure=125, flow=1000))
        diagnosis = self.send(
            "diagnose", event_generation=2, baseline=base["digest"])
        orders = self.send(
            "dispatch", request="event-orders", diagnosis=diagnosis["digest"])
        return base, diagnosis, orders

    def mixed_event(self):
        base, initial, orders = self.initial_event()
        self.send("upload", receipt=receipt(
            "north", source="clamp", generation=2,
            header_generation=2, pressure=100, flow=1000))
        mixed = self.send(
            "diagnose", event_generation=2, baseline=base["digest"])
        return base, initial, orders, mixed
