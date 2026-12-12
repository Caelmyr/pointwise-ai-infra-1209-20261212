"""Normalize cooling-loop configuration and measurement receipts."""

from flowguard.intake.contracts import (digest, integer, key, object_fields,
                                       unique_keys)


def normalize_config(raw):
    object_fields(raw, {"loop", "header", "zones", "baseline_generation",
                        "tolerance_bps"})
    return {
        "loop": key(raw["loop"], "loop"),
        "header": key(raw["header"], "header"),
        "zones": unique_keys(raw["zones"], "zone", 16),
        "baseline_generation": integer(
            raw["baseline_generation"], "baseline generation", 1, 2**53 - 1),
        "tolerance_bps": integer(
            raw["tolerance_bps"], "tolerance bps", 1, 10000),
    }


def normalize_scalar(raw, config, zone):
    object_fields(raw, {"sample", "elapsed", "pressure", "flow", "valve"})
    elapsed = integer(raw["elapsed"], "elapsed", 0, 2**53 - 1)
    if elapsed % 100:
        raise ValueError("sample elapsed must lie on the 100-unit cycle grid")
    return {
        "zone": zone,
        "sample": integer(raw["sample"], "sample", 0, 2**53 - 1),
        "elapsed": elapsed,
        "pressure": integer(raw["pressure"], "pressure", 1, 10**12),
        "flow": integer(raw["flow"], "flow", 1, 10**12),
        "valve": integer(raw["valve"], "valve", 0, 100),
    }


def normalize_receipt(raw, config):
    object_fields(raw, {"loop", "header", "zone", "source", "generation",
                        "header_generation", "chunks"})
    if key(raw["loop"], "loop") != config["loop"]:
        raise ValueError("receipt belongs to another cooling loop")
    if key(raw["header"], "header") != config["header"]:
        raise ValueError("receipt belongs to another pump header")
    zone = key(raw["zone"], "zone")
    if zone not in config["zones"]:
        raise ValueError("receipt names an undeclared cooling zone")
    source = key(raw["source"], "source")
    if source not in {"primary", "clamp"}:
        raise ValueError("measurement source must be primary or clamp")
    generation = integer(raw["generation"], "generation", 1, 2**53 - 1)
    header_generation = integer(
        raw["header_generation"], "header generation", 1, 2**53 - 1)
    chunks = raw["chunks"]
    if not isinstance(chunks, list) or not 1 <= len(chunks) <= 32768:
        raise ValueError("chunks must contain one to 32768 arrays")
    rows = {}
    for chunk in chunks:
        if not isinstance(chunk, list) or len(chunk) > 32768:
            raise ValueError("each chunk must be an array")
        for value in chunk:
            row = normalize_scalar(value, config, zone)
            prior = rows.get(row["sample"])
            if prior is not None and prior != row:
                raise ValueError("one sample id carries conflicting measurements")
            rows[row["sample"]] = row
    if not rows:
        raise ValueError("measurement receipt contains no samples")
    content = {
        "loop": config["loop"],
        "header": config["header"],
        "zone": zone,
        "source": source,
        "generation": generation,
        "header_generation": header_generation,
        "rows": [rows[sample] for sample in sorted(rows)],
    }
    return {**content, "digest": digest(content)}


def receipt_key(receipt):
    return f"{receipt['source']}:{receipt['zone']}:{receipt['generation']}"


def receipt_summary(receipt):
    pressures = [row["pressure"] for row in receipt["rows"]]
    flows = [row["flow"] for row in receipt["rows"]]
    valves = [row["valve"] for row in receipt["rows"]]
    return {
        "source": receipt["source"],
        "zone": receipt["zone"],
        "generation": receipt["generation"],
        "header_generation": receipt["header_generation"],
        "digest": receipt["digest"],
        "samples": len(receipt["rows"]),
        "pressure": {"minimum": min(pressures), "maximum": max(pressures)},
        "flow": {"minimum": min(flows), "maximum": max(flows)},
        "valve": {"minimum": min(valves), "maximum": max(valves)},
    }


def receipt_delta(previous, current):
    if (previous["source"] != current["source"]
            or previous["zone"] != current["zone"]):
        raise ValueError("receipt delta requires one source and zone")
    old = {row["sample"]: row for row in previous["rows"]}
    new = {row["sample"]: row for row in current["rows"]}
    shared = old.keys() & new.keys()
    changed = []
    for sample in sorted(shared):
        deltas = {
            field: new[sample][field] - old[sample][field]
            for field in ("pressure", "flow", "valve")
            if new[sample][field] != old[sample][field]
        }
        if deltas:
            changed.append({"sample": sample, "deltas": deltas})
    old_flow = sorted(row["flow"] for row in previous["rows"])
    new_flow = sorted(row["flow"] for row in current["rows"])
    return {
        "source": current["source"],
        "zone": current["zone"],
        "from_generation": previous["generation"],
        "to_generation": current["generation"],
        "added": sorted(new.keys() - old.keys()),
        "removed": sorted(old.keys() - new.keys()),
        "unchanged": len(shared) - len(changed),
        "changed": changed,
        "flow_center_delta": (
            new_flow[len(new_flow) // 2] - old_flow[len(old_flow) // 2]),
    }


def receipt_sample_ids(receipt):
    return tuple(row["sample"] for row in receipt["rows"])


def receipt_cycle_span(receipt):
    elapsed = [row["elapsed"] for row in receipt["rows"]]
    return {"first": min(elapsed), "last": max(elapsed),
            "cycles": (max(elapsed) - min(elapsed)) // 100 + 1}


def receipt_inventory(receipts, config):
    inventory = {
        zone: {"primary": [], "clamp": []}
        for zone in config["zones"]
    }
    for receipt in receipts:
        if receipt["zone"] not in inventory:
            raise ValueError("receipt inventory contains a foreign zone")
        inventory[receipt["zone"]][receipt["source"]].append(receipt["generation"])
    for zone in inventory.values():
        zone["primary"].sort()
        zone["clamp"].sort()
    return inventory
