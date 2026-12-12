"""Scope validation records."""

from dataclasses import dataclass
from flowguard.intake.contracts import digest


@dataclass(frozen=True)
class ScopeCheck:
    loop: str
    header: str
    evidence: str
    selected_zones: tuple
    direct_zones: tuple
    extrapolated_zones: tuple
    unresolved_zones: tuple
    needs_recheck: tuple

    def content(self):
        return {
            "loop": self.loop,
            "header": self.header,
            "evidence": self.evidence,
            "selected_zones": list(self.selected_zones),
            "direct_zones": list(self.direct_zones),
            "extrapolated_zones": list(self.extrapolated_zones),
            "unresolved_zones": list(self.unresolved_zones),
            "needs_recheck": list(self.needs_recheck),
        }

    def as_record(self):
        content = self.content()
        return {**content, "digest": digest(content)}
