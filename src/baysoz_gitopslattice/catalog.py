"""Rule catalog and machine-readable metadata for SARIF and JSON reports.

Maintained by Baysöz Labs <baysozlabs@proton.me>.
"""

from __future__ import annotations

from dataclasses import dataclass

from .model import Severity

__all__ = ["RULES", "Rule"]


@dataclass(frozen=True, slots=True)
class Rule:
    """Static description of a single reconciliation rule."""

    rule_id: str
    name: str
    default_severity: Severity
    description: str


RULES: dict[str, Rule] = {
    "GITOPS001": Rule(
        rule_id="GITOPS001",
        name="FluxDependencyCycle",
        default_severity=Severity.CRITICAL,
        description=(
            "A Flux Kustomization or HelmRelease dependsOn graph contains a cycle, "
            "so the participating objects can never become Ready."
        ),
    ),
    "GITOPS002": Rule(
        rule_id="GITOPS002",
        name="DanglingDependency",
        default_severity=Severity.MEDIUM,
        description=(
            "A Flux dependsOn entry references an object that is absent from the "
            "scanned corpus, leaving the dependency unresolved."
        ),
    ),
    "GITOPS003": Rule(
        rule_id="GITOPS003",
        name="MissingReadinessGate",
        default_severity=Severity.HIGH,
        description=(
            "A depended-upon Flux Kustomization has wait disabled and no healthChecks, "
            "so dependents can proceed before its workloads are healthy."
        ),
    ),
    "GITOPS004": Rule(
        rule_id="GITOPS004",
        name="IgnoredHealthChecks",
        default_severity=Severity.LOW,
        description=(
            "A Flux Kustomization sets wait=true and also declares healthChecks; "
            "Flux ignores healthChecks when wait is true, making the entries dead configuration."
        ),
    ),
    "GITOPS005": Rule(
        rule_id="GITOPS005",
        name="DualOwnership",
        default_severity=Severity.HIGH,
        description=(
            "A Kubernetes object carries both Argo CD instance ownership and Flux "
            "kustomize ownership labels, indicating two reconcilers fight over it."
        ),
    ),
    "GITOPS006": Rule(
        rule_id="GITOPS006",
        name="AutomatedWithoutSelfHeal",
        default_severity=Severity.MEDIUM,
        description=(
            "An Argo CD Application enables automated sync but not selfHeal, so drift "
            "is detected yet never corrected automatically."
        ),
    ),
    "GITOPS007": Rule(
        rule_id="GITOPS007",
        name="CustomResourceBeforeDefinition",
        default_severity=Severity.CRITICAL,
        description=(
            "An Argo CD managed custom resource is ordered before or in the same sync "
            "wave as its CustomResourceDefinition, risking apply-time rejection."
        ),
    ),
    "GITOPS008": Rule(
        rule_id="GITOPS008",
        name="ApplicationSetNameCollision",
        default_severity=Severity.HIGH,
        description=(
            "An ApplicationSet list generator yields multiple elements while the "
            "template application name is constant, so every generated Application collides."
        ),
    ),
    "GITOPS009": Rule(
        rule_id="GITOPS009",
        name="DuplicateApplicationIdentity",
        default_severity=Severity.MEDIUM,
        description=(
            "Two or more Argo CD Applications share the same namespace and name, "
            "producing conflicting desired state for one object identity."
        ),
    ),
}
