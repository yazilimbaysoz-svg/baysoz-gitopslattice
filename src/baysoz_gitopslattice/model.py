"""Core data model shared by the Baysöz Labs GitOps reconciliation oracle."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

__all__ = ["SEVERITY_RANK", "Finding", "Resource", "ScanResult", "Severity"]


class Severity(StrEnum):
    """Finding severities ordered from informational to release-blocking."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


SEVERITY_RANK: dict[Severity, int] = {
    Severity.INFO: 0,
    Severity.LOW: 1,
    Severity.MEDIUM: 2,
    Severity.HIGH: 3,
    Severity.CRITICAL: 4,
}


def _rank(severity: Severity) -> int:
    return SEVERITY_RANK[severity]


@dataclass(slots=True)
class Resource:
    """A single Kubernetes object parsed from a manifest document."""

    path: str
    doc_index: int
    api_version: str
    kind: str
    name: str
    namespace: str = ""
    labels: dict[str, str] = field(default_factory=dict)
    annotations: dict[str, str] = field(default_factory=dict)
    body: dict[str, Any] = field(default_factory=dict)
    line: int | None = None

    @property
    def group(self) -> str:
        """Return the API group (empty string for the core API group)."""
        if "/" in self.api_version:
            return self.api_version.split("/", 1)[0]
        return ""

    @property
    def locator(self) -> str:
        """Return a compact human-readable object locator."""
        namespace = f"{self.namespace}/" if self.namespace else ""
        if self.name:
            return f"{self.kind}/{namespace}{self.name}"
        return self.kind


@dataclass(frozen=True, slots=True)
class Finding:
    """A single deterministic rule violation."""

    rule_id: str
    severity: Severity
    message: str
    path: str
    line: int | None = None
    resource: str = ""
    evidence: tuple[str, ...] = ()

    @property
    def sort_key(self) -> tuple[str, int, str, str]:
        """Stable ordering key used to keep every output format deterministic."""
        return (self.path, self.line or 0, self.rule_id, self.message)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the finding into a JSON-compatible mapping."""
        return {
            "rule_id": self.rule_id,
            "severity": self.severity.value,
            "message": self.message,
            "path": self.path,
            "line": self.line,
            "resource": self.resource,
            "evidence": list(self.evidence),
        }


@dataclass(slots=True)
class ScanResult:
    """Aggregate result of a full repository scan."""

    findings: list[Finding]
    files_scanned: int
    documents_scanned: int

    def sorted_findings(self) -> list[Finding]:
        """Return findings in a stable, path-oriented order."""
        return sorted(self.findings, key=lambda finding: finding.sort_key)

    def counts(self) -> dict[str, int]:
        """Return per-severity counts, including zero-valued severities."""
        counts = {severity.value: 0 for severity in Severity}
        for finding in self.findings:
            counts[finding.severity.value] += 1
        return counts

    def worst(self) -> Severity | None:
        """Return the highest severity present, or None when the scan is clean."""
        if not self.findings:
            return None
        return max((finding.severity for finding in self.findings), key=_rank)

    def fails(self, threshold: Severity | None) -> bool:
        """Return True when any finding reaches the supplied failure threshold."""
        if threshold is None:
            return False
        limit = SEVERITY_RANK[threshold]
        return any(SEVERITY_RANK[finding.severity] >= limit for finding in self.findings)
