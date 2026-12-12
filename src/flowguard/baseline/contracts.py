"""Stable baseline profile records."""

from dataclasses import dataclass
from flowguard.intake.contracts import digest


@dataclass(frozen=True)
class ZoneProfile:
    zone: str
    source: str
    generation: int
    header_generation: int
    samples: int
    center: int
    minimum: int
    maximum: int
    lower_band: int
    upper_band: int

    @property
    def spread(self):
        return self.upper_band - self.lower_band

    def as_record(self):
        return {
            "zone": self.zone,
            "source": self.source,
            "generation": self.generation,
            "header_generation": self.header_generation,
            "samples": self.samples,
            "center": self.center,
            "minimum": self.minimum,
            "maximum": self.maximum,
            "lower_band": self.lower_band,
            "upper_band": self.upper_band,
            "spread": self.spread,
        }

    @classmethod
    def from_record(cls, record):
        return cls(
            record["zone"], record["source"], record["generation"],
            record["header_generation"], record["samples"], record["center"],
            record["minimum"], record["maximum"], record["lower_band"],
            record["upper_band"])


@dataclass(frozen=True)
class Baseline:
    loop: str
    header: str
    source: str
    generation: int
    profiles: dict

    def content(self):
        return {
            "loop": self.loop,
            "header": self.header,
            "source": self.source,
            "generation": self.generation,
            "profiles": {
                zone: profile.as_record()
                for zone, profile in sorted(self.profiles.items())
            },
        }

    def as_record(self):
        content = self.content()
        return {**content, "digest": digest(content)}
