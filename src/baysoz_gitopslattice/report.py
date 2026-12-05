"""Human-readable and JSON report rendering.

Maintained by Baysöz Labs <baysozlabs@proton.me>.
"""

from __future__ import annotations

import json
from typing import Any

from .model import ScanResult, Severity

__all__ = ["ATTRIBUTION", "BANNER", "render_json", "render_text"]

ATTRIBUTION = "Baysöz Labs <baysozlabs@proton.me>"
BANNER = "GitOps Reconciliation Oracle — Baysöz Labs <baysozlabs@proton.me>"

_SEVERITY_ORDER = (
    Severity.CRITICAL,
    Severity.HIGH,
    Severity.MEDIUM,
    Severity.LOW,
    Severity.INFO,
)


def _summary(result: ScanResult) -> dict[str, Any]:
    counts = result.counts()
    worst = result.worst()
    return {
        "total": len(result.findings),
        "by_severity": counts,
        "worst": worst.value if worst is not None else None,
    }


def render_text(result: ScanResult, version: str, threshold: Severity | None) -> str:
    """Render a stable, line-oriented report suitable for terminals and logs."""
    findings = result.sorted_findings()
    counts = result.counts()
    worst = result.worst()
    gate = "FAIL" if result.fails(threshold) else "PASS"
    threshold_label = threshold.value if threshold is not None else "none"

    lines: list[str] = [
        BANNER,
        f"Version: {version} | License: MIT | https://github.com/yazilimbaysoz-svg/baysoz-gitopslattice",
        "",
        f"Scanned: {result.files_scanned} file(s), {result.documents_scanned} YAML document(s)",
        "Findings: "
        + str(len(findings))
        + " ("
        + ", ".join(
            f"{severity.value}={counts[severity.value]}" for severity in _SEVERITY_ORDER
        )
        + ")",
        (
            f"Worst severity: {worst.value if worst is not None else 'none'} | "
            f"Gate (fail-on={threshold_label}): {gate}"
        ),
    ]

    if not findings:
        lines.extend(["", "No reconciliation-graph violations detected.", ""])
        return "\n".join(lines)

    lines.append("")
    for finding in findings:
        location = finding.path
        if finding.line is not None:
            location = f"{location}:{finding.line}"
        lines.append(f"[{finding.severity.value.upper()}] {finding.rule_id} {location}")
        if finding.resource:
            lines.append(f"  resource: {finding.resource}")
        lines.append(f"  {finding.message}")
        for item in finding.evidence:
            lines.append(f"  evidence: {item}")
        lines.append("")
    return "\n".join(lines)


def render_json(result: ScanResult, version: str) -> str:
    """Render a deterministic JSON report for machines and dashboards."""
    document: dict[str, Any] = {
        "tool": "gitopslattice",
        "version": version,
        "author": ATTRIBUTION,
        "license": "MIT",
        "scanned": {
            "files": result.files_scanned,
            "documents": result.documents_scanned,
        },
        "summary": _summary(result),
        "findings": [finding.to_dict() for finding in result.sorted_findings()],
    }
    return json.dumps(document, indent=2, ensure_ascii=False)
