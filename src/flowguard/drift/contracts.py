"""Diagnosis records shared with evidence and work orders."""

from dataclasses import dataclass
from flowguard.intake.contracts import digest


@dataclass(frozen=True)
class ZoneFinding:
    zone: str
    primary_value: int
    primary_bps: int
    alert: bool
    reference_value: int | None
    reference_bps: int | None
    status: str

    def as_record(self):
        return {
            "primary_value": self.primary_value,
            "primary_bps": self.primary_bps,
            "alert": self.alert,
            "reference_value": self.reference_value,
            "reference_bps": self.reference_bps,
            "status": self.status,
        }


@dataclass(frozen=True)
class Diagnosis:
    loop: str
    header: str
    baseline: str
    generation: int
    header_generation: int
    tolerance_bps: int
    findings: dict
    common_group: tuple
    common_offset_possible: bool
    sources: dict

    def content(self):
        return {
            "loop": self.loop,
            "header": self.header,
            "baseline": self.baseline,
            "generation": self.generation,
            "header_generation": self.header_generation,
            "tolerance_bps": self.tolerance_bps,
            "findings": {
                zone: finding.as_record()
                for zone, finding in sorted(self.findings.items())
            },
            "common_group": list(self.common_group),
            "common_offset_possible": self.common_offset_possible,
            "sources": dict(sorted(self.sources.items())),
        }

    def as_record(self):
        content = self.content()
        return {**content, "digest": digest(content)}

    @classmethod
    def from_record(cls, record):
        names = ("loop", "header", "baseline", "generation",
                 "header_generation", "tolerance_bps", "findings",
                 "common_group", "common_offset_possible", "sources")
        content = {name: record[name] for name in names}
        if digest(content) != record["digest"]:
            raise ValueError("diagnosis checksum does not match its findings")
        findings = {
            zone: ZoneFinding(zone=zone, **raw)
            for zone, raw in content["findings"].items()
        }
        return cls(
            content["loop"], content["header"], content["baseline"],
            content["generation"], content["header_generation"],
            content["tolerance_bps"], findings,
            tuple(content["common_group"]),
            content["common_offset_possible"], content["sources"])
