"""Portable evidence bundle handed to work-order dispatch."""

from dataclasses import dataclass
from flowguard.intake.contracts import digest


@dataclass(frozen=True)
class EvidenceBundle:
    loop: str
    header: str
    diagnosis: str
    baseline: str
    generation: int
    header_generation: int
    direct_zones: tuple
    uncertain_zones: tuple
    confirmed_zones: tuple
    common_group: tuple
    common_release_possible: bool
    sources: dict

    def content(self):
        return {
            "loop": self.loop,
            "header": self.header,
            "diagnosis": self.diagnosis,
            "baseline": self.baseline,
            "generation": self.generation,
            "header_generation": self.header_generation,
            "direct_zones": list(self.direct_zones),
            "uncertain_zones": list(self.uncertain_zones),
            "confirmed_zones": list(self.confirmed_zones),
            "common_group": list(self.common_group),
            "common_release_possible": self.common_release_possible,
            "sources": dict(sorted(self.sources.items())),
        }

    def as_record(self):
        content = self.content()
        return {**content, "digest": digest(content)}

    @classmethod
    def from_record(cls, record):
        names = ("loop", "header", "diagnosis", "baseline", "generation",
                 "header_generation", "direct_zones", "uncertain_zones",
                 "confirmed_zones", "common_group",
                 "common_release_possible", "sources")
        content = {name: record[name] for name in names}
        if digest(content) != record["digest"]:
            raise ValueError("evidence bundle checksum is invalid")
        return cls(
            content["loop"], content["header"], content["diagnosis"],
            content["baseline"], content["generation"],
            content["header_generation"], tuple(content["direct_zones"]),
            tuple(content["uncertain_zones"]),
            tuple(content["confirmed_zones"]), tuple(content["common_group"]),
            content["common_release_possible"], content["sources"])
