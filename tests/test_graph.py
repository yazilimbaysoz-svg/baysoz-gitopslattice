"""Tests for the Baysöz Labs GitOps reconciliation oracle (baysozlabs@proton.me)."""

from __future__ import annotations

import textwrap

from baysoz_gitopslattice.graph import analyze_dependencies, build_dependency_graph
from baysoz_gitopslattice.loader import parse_documents


def _resources(body: str):
    resources, _ = parse_documents(textwrap.dedent(body), "inline.yaml")
    return resources


def _rule_ids(findings) -> list[str]:
    return [finding.rule_id for finding in findings]


KUSTOMIZATION = """
apiVersion: kustomize.toolkit.fluxcd.io/v1
kind: Kustomization
metadata:
  name: {name}
  namespace: flux-system
spec:
  interval: 5m
  prune: true
{extra}
"""


def test_two_node_cycle_is_critical() -> None:
    resources = _resources(
        KUSTOMIZATION.format(name="a", extra="  dependsOn:\n    - name: b")
        + "---"
        + KUSTOMIZATION.format(name="b", extra="  dependsOn:\n    - name: a")
    )
    findings = analyze_dependencies(resources)
    cycles = [finding for finding in findings if finding.rule_id == "GITOPS001"]
    assert len(cycles) == 1
    assert cycles[0].severity.value == "critical"
    assert "Kustomization/flux-system/a" in cycles[0].message
    assert "Kustomization/flux-system/b" in cycles[0].message


def test_self_dependency_is_a_cycle() -> None:
    resources = _resources(KUSTOMIZATION.format(name="a", extra="  dependsOn:\n    - name: a"))
    findings = analyze_dependencies(resources)
    assert _rule_ids(findings).count("GITOPS001") == 1


def test_three_node_cycle_is_reported_once() -> None:
    resources = _resources(
        KUSTOMIZATION.format(name="a", extra="  dependsOn:\n    - name: b")
        + "---"
        + KUSTOMIZATION.format(name="b", extra="  dependsOn:\n    - name: c")
        + "---"
        + KUSTOMIZATION.format(name="c", extra="  dependsOn:\n    - name: a")
    )
    findings = analyze_dependencies(resources)
    assert _rule_ids(findings).count("GITOPS001") == 1


def test_acyclic_graph_has_no_cycle_finding() -> None:
    resources = _resources(
        KUSTOMIZATION.format(name="a", extra="  dependsOn:\n    - name: b")
        + "---"
        + KUSTOMIZATION.format(name="b", extra="")
    )
    findings = analyze_dependencies(resources)
    assert "GITOPS001" not in _rule_ids(findings)


def test_dangling_dependency_can_be_disabled() -> None:
    resources = _resources(KUSTOMIZATION.format(name="a", extra="  dependsOn:\n    - name: ghost"))
    enabled = analyze_dependencies(resources, check_dangling=True)
    disabled = analyze_dependencies(resources, check_dangling=False)
    assert "GITOPS002" in _rule_ids(enabled)
    assert "GITOPS002" not in _rule_ids(disabled)


def test_depended_on_kustomization_without_readiness_gate() -> None:
    resources = _resources(
        KUSTOMIZATION.format(name="consumer", extra="  dependsOn:\n    - name: backend")
        + "---"
        + KUSTOMIZATION.format(name="backend", extra="  wait: false")
    )
    findings = analyze_dependencies(resources)
    ids = _rule_ids(findings)
    assert "GITOPS003" in ids
    assert "GITOPS004" not in ids


def test_depended_on_kustomization_with_wait_is_gated() -> None:
    resources = _resources(
        KUSTOMIZATION.format(name="consumer", extra="  dependsOn:\n    - name: backend")
        + "---"
        + KUSTOMIZATION.format(name="backend", extra="  wait: true")
    )
    findings = analyze_dependencies(resources)
    assert "GITOPS003" not in _rule_ids(findings)


def test_health_checks_provide_gating_without_wait() -> None:
    backend = KUSTOMIZATION.format(
        name="backend",
        extra=(
            "  healthChecks:\n"
            "    - apiVersion: apps/v1\n"
            "      kind: Deployment\n"
            "      name: web\n"
            "      namespace: default"
        ),
    )
    resources = _resources(
        KUSTOMIZATION.format(name="consumer", extra="  dependsOn:\n    - name: backend")
        + "---"
        + backend
    )
    findings = analyze_dependencies(resources)
    ids = _rule_ids(findings)
    assert "GITOPS003" not in ids
    assert "GITOPS004" not in ids


def test_wait_true_marks_health_checks_as_ignored() -> None:
    backend = KUSTOMIZATION.format(
        name="backend",
        extra=(
            "  wait: true\n"
            "  healthChecks:\n"
            "    - apiVersion: apps/v1\n"
            "      kind: Deployment\n"
            "      name: web\n"
            "      namespace: default"
        ),
    )
    resources = _resources(
        KUSTOMIZATION.format(name="consumer", extra="  dependsOn:\n    - name: backend")
        + "---"
        + backend
    )
    findings = analyze_dependencies(resources)
    ignored = [finding for finding in findings if finding.rule_id == "GITOPS004"]
    assert len(ignored) == 1
    assert ignored[0].severity.value == "low"


def test_helmrelease_dependencies_are_graphed() -> None:
    body = """
    apiVersion: helm.toolkit.fluxcd.io/v2
    kind: HelmRelease
    metadata:
      name: a
      namespace: apps
    spec:
      dependsOn:
        - name: b
    ---
    apiVersion: helm.toolkit.fluxcd.io/v2
    kind: HelmRelease
    metadata:
      name: b
      namespace: apps
    spec:
      dependsOn:
        - name: a
    """
    resources = _resources(body)
    findings = analyze_dependencies(resources)
    assert "GITOPS001" in _rule_ids(findings)
    assert "GITOPS003" not in _rule_ids(findings)


def test_cross_namespace_dependency_target_resolution() -> None:
    resources = _resources(
        KUSTOMIZATION.format(
            name="consumer",
            extra="  dependsOn:\n    - name: backend\n      namespace: platform",
        )
        + "---"
        + """
        apiVersion: kustomize.toolkit.fluxcd.io/v1
        kind: Kustomization
        metadata:
          name: backend
          namespace: platform
        spec:
          interval: 5m
          prune: true
          wait: true
        """
    )
    nodes, adjacency = build_dependency_graph(resources)
    assert ("Kustomization", "platform", "backend") in nodes
    assert ("Kustomization", "platform", "backend") in adjacency[
        ("Kustomization", "flux-system", "consumer")
    ]
    assert "GITOPS002" not in _rule_ids(analyze_dependencies(resources))


def test_deep_dependency_chain_does_not_hit_recursion_limit() -> None:
    count = 1200
    documents = []
    for index in range(count):
        extra = f"  dependsOn:\n    - name: k{index + 1}" if index + 1 < count else ""
        extra += "\n  wait: true"
        documents.append(KUSTOMIZATION.format(name=f"k{index}", extra=extra))
    findings = analyze_dependencies(_resources("---".join(documents)))
    assert findings == []
