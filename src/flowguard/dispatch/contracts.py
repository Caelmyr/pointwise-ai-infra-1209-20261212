"""Maintenance work-order records."""

from dataclasses import dataclass
from flowguard.intake.contracts import digest


@dataclass(frozen=True)
class WorkOrder:
    ticket: str
    request: str
    loop: str
    header: str
    zone: str
    kind: str
    status: str
    evidence: str
    diagnosis: str
    header_generation: int
    sources: dict
    policy: str = "uniform"
    measurement_generation: int = 0
    superseded_by: str | None = None

    def content(self):
        return {
            "ticket": self.ticket,
            "request": self.request,
            "loop": self.loop,
            "header": self.header,
            "zone": self.zone,
            "kind": self.kind,
            "status": self.status,
            "evidence": self.evidence,
            "diagnosis": self.diagnosis,
            "header_generation": self.header_generation,
            "sources": dict(sorted(self.sources.items())),
            "policy": self.policy,
            "measurement_generation": self.measurement_generation,
            "superseded_by": self.superseded_by,
        }

    def as_record(self):
        content = self.content()
        return {**content, "digest": digest(content)}

    @classmethod
    def from_record(cls, record):
        names = ("ticket", "request", "loop", "header", "zone", "kind",
                 "status", "evidence", "diagnosis", "header_generation",
                 "sources")
        content = {name: record[name] for name in names}
        # Records written before the adoption policy existed carry only the
        # base fields; their checksum therefore covers only those fields.
        for name, default in (
                ("policy", "uniform"), ("measurement_generation", 0),
                ("superseded_by", None)):
            if name in record:
                content[name] = record[name]
            else:
                content[name] = default
        covered = {
            name: value for name, value in content.items()
            if name in record
        }
        if digest(covered) != record["digest"]:
            raise ValueError("work-order checksum is invalid")
        return cls(**content)
