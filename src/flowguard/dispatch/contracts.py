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
        if digest(content) != record["digest"]:
            raise ValueError("work-order checksum is invalid")
        return cls(**content)
