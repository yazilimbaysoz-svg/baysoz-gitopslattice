"""SARIF 2.1.0 rendering for CI security and code-scanning ingestion.

Maintained by Baysöz Labs <baysozlabs@proton.me>.
"""

from __future__ import annotations

import json
from typing import Any

from .catalog import RULES
from .model import ScanResult, Severity

__all__ = ["to_sarif"]

_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
_HOMEPAGE = "https://github.com/yazilimbaysoz-svg/baysoz-gitopslattice"
_LEVEL = {
    Severity.CRITICAL: "error",
    Severity.HIGH: "error",
    Severity.MEDIUM: "warning",
    Severity.LOW: "note",
    Severity.INFO: "note",
}


def _rule_descriptors() -> tuple[list[dict[str, Any]], dict[str, int]]:
    descriptors: list[dict[str, Any]] = []
    index: dict[str, int] = {}
    for position, rule_id in enumerate(sorted(RULES)):
        rule = RULES[rule_id]
        index[rule_id] = position
        descriptors.append(
            {
                "id": rule.rule_id,
                "name": rule.name,
                "shortDescription": {"text": rule.description},
                "fullDescription": {"text": rule.description},
                "defaultConfiguration": {"level": _LEVEL[rule.default_severity]},
                "helpUri": _HOMEPAGE,
            }
        )
    return descriptors, index


def to_sarif(result: ScanResult, version: str) -> str:
    """Render a deterministic SARIF 2.1.0 document as pretty-printed JSON."""
    descriptors, index = _rule_descriptors()
    results: list[dict[str, Any]] = []
    for finding in result.sorted_findings():
        results.append(
            {
                "ruleId": finding.rule_id,
                "ruleIndex": index.get(finding.rule_id, 0),
                "level": _LEVEL[finding.severity],
                "message": {"text": finding.message},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": finding.path},
                            "region": {"startLine": finding.line or 1},
                        }
                    }
                ],
                "properties": {
                    "severity": finding.severity.value,
                    "resource": finding.resource,
                    "evidence": list(finding.evidence),
                },
            }
        )

    document: dict[str, Any] = {
        "$schema": _SCHEMA,
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "gitopslattice",
                        "fullName": "Baysöz Labs GitOps Reconciliation Oracle",
                        "version": version,
                        "semanticVersion": version,
                        "organization": "Baysöz Labs <baysozlabs@proton.me>",
                        "informationUri": _HOMEPAGE,
                        "rules": descriptors,
                    }
                },
                "results": results,
                "columnKind": "utf16CodeUnits",
            }
        ],
    }
    return json.dumps(document, indent=2, ensure_ascii=False)
