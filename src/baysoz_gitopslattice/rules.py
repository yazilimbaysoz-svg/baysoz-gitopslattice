"""Rule orchestration and deterministic de-duplication.

Maintained by Baysöz Labs <baysozlabs@proton.me>.
"""

from __future__ import annotations

from .argo import analyze_argo, analyze_documents
from .graph import analyze_dependencies
from .model import Finding, Resource, ScanResult

__all__ = ["run_rules"]


def _dedupe(findings: list[Finding]) -> list[Finding]:
    seen: set[tuple[str, str, int, str, str]] = set()
    unique: list[Finding] = []
    for finding in findings:
        key = (
            finding.rule_id,
            finding.path,
            finding.line or 0,
            finding.resource,
            finding.message,
        )
        if key in seen:
            continue
        seen.add(key)
        unique.append(finding)
    return unique


def run_rules(
    resources: list[Resource],
    files_scanned: int,
    documents_scanned: int,
    check_dangling: bool = True,
) -> ScanResult:
    """Execute every rule and return a stable, de-duplicated scan result."""
    findings: list[Finding] = []
    findings.extend(analyze_dependencies(resources, check_dangling=check_dangling))
    findings.extend(analyze_argo(resources))
    findings.extend(analyze_documents(resources))
    return ScanResult(
        findings=_dedupe(findings),
        files_scanned=files_scanned,
        documents_scanned=documents_scanned,
    )
