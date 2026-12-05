"""Flux dependency-graph analysis for the GitOps reconciliation oracle.

Maintained by Baysöz Labs <baysozlabs@proton.me>.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from .model import Finding, Resource, Severity

__all__ = ["analyze_dependencies", "build_dependency_graph"]

NodeKey = tuple[str, str, str]

_FLUX_GROUPS = {
    "Kustomization": "kustomize.toolkit.fluxcd.io",
    "HelmRelease": "helm.toolkit.fluxcd.io",
}


def _render(key: NodeKey) -> str:
    kind, namespace, name = key
    return f"{kind}/{namespace}/{name}" if namespace else f"{kind}/{name}"


def _flux_nodes(resources: list[Resource]) -> dict[NodeKey, Resource]:
    nodes: dict[NodeKey, Resource] = {}
    for resource in resources:
        expected_group = _FLUX_GROUPS.get(resource.kind)
        if expected_group is None or resource.group != expected_group or not resource.name:
            continue
        nodes[(resource.kind, resource.namespace, resource.name)] = resource
    return nodes


def _dependencies(node: Resource) -> list[NodeKey]:
    spec = node.body.get("spec")
    if not isinstance(spec, dict):
        return []
    dependencies = spec.get("dependsOn")
    if not isinstance(dependencies, list):
        return []
    targets: list[NodeKey] = []
    for dependency in dependencies:
        if not isinstance(dependency, dict):
            continue
        name = dependency.get("name")
        if not isinstance(name, str) or not name:
            continue
        namespace = dependency.get("namespace")
        if not isinstance(namespace, str) or not namespace:
            namespace = node.namespace
        targets.append((node.kind, namespace, name))
    return targets


def build_dependency_graph(
    resources: list[Resource],
) -> tuple[dict[NodeKey, Resource], dict[NodeKey, list[NodeKey]]]:
    """Build the deterministic Flux dependsOn graph for the scanned resources."""
    nodes = _flux_nodes(resources)
    adjacency: dict[NodeKey, list[NodeKey]] = {key: [] for key in nodes}
    for key in sorted(nodes):
        for target in _dependencies(nodes[key]):
            if target not in adjacency[key]:
                adjacency[key].append(target)
    for key in adjacency:
        adjacency[key].sort()
    return nodes, adjacency


def _canonical_cycle(cycle: list[NodeKey]) -> tuple[NodeKey, ...]:
    rotations = [tuple(cycle[index:] + cycle[:index]) for index in range(len(cycle))]
    return min(rotations)


def _find_cycles(
    nodes: dict[NodeKey, Resource], adjacency: dict[NodeKey, list[NodeKey]]
) -> list[tuple[NodeKey, ...]]:
    """Find every directed cycle with an explicit stack (no recursion limit)."""
    state: dict[NodeKey, int] = {}
    cycles: list[tuple[NodeKey, ...]] = []
    seen: set[tuple[NodeKey, ...]] = set()

    for start in sorted(nodes):
        if state.get(start, 0) != 0:
            continue
        path: list[NodeKey] = [start]
        positions: dict[NodeKey, int] = {start: 0}
        state[start] = 1
        stack: list[tuple[NodeKey, Iterator[NodeKey]]] = [
            (start, iter(adjacency.get(start, ())))
        ]
        while stack:
            node, iterator = stack[-1]
            descended = False
            for target in iterator:
                if target not in nodes:
                    continue
                target_state = state.get(target, 0)
                if target_state == 0:
                    state[target] = 1
                    positions[target] = len(path)
                    path.append(target)
                    stack.append((target, iter(adjacency.get(target, ()))))
                    descended = True
                    break
                if target_state == 1:
                    canonical = _canonical_cycle(path[positions[target] :])
                    if canonical not in seen:
                        seen.add(canonical)
                        cycles.append(canonical)
            if descended:
                continue
            stack.pop()
            positions.pop(node, None)
            path.pop()
            state[node] = 2
    return cycles


def _spec(node: Resource) -> dict[str, Any]:
    spec = node.body.get("spec")
    return spec if isinstance(spec, dict) else {}


def analyze_dependencies(resources: list[Resource], check_dangling: bool = True) -> list[Finding]:
    """Run GITOPS001-GITOPS004 against the Flux dependency graph."""
    nodes, adjacency = build_dependency_graph(resources)
    findings: list[Finding] = []

    for cycle in _find_cycles(nodes, adjacency):
        path = " -> ".join([_render(key) for key in cycle] + [_render(cycle[0])])
        first = nodes[cycle[0]]
        findings.append(
            Finding(
                rule_id="GITOPS001",
                severity=Severity.CRITICAL,
                message=f"Flux dependency cycle detected: {path}",
                path=first.path,
                line=first.line,
                resource=first.locator,
                evidence=tuple(path.split(" -> ")),
            )
        )

    if check_dangling:
        for key in sorted(adjacency):
            node = nodes[key]
            for target in adjacency[key]:
                if target in nodes:
                    continue
                findings.append(
                    Finding(
                        rule_id="GITOPS002",
                        severity=Severity.MEDIUM,
                        message=(
                            "dependsOn target is not present in the scanned corpus: "
                            f"{_render(target)}"
                        ),
                        path=node.path,
                        line=node.line,
                        resource=node.locator,
                        evidence=(f"{_render(key)} -> {_render(target)}",),
                    )
                )

    depended_on: set[NodeKey] = set()
    for key in adjacency:
        for target in adjacency[key]:
            if target in nodes:
                depended_on.add(target)

    for key in sorted(depended_on):
        node = nodes[key]
        if node.kind != "Kustomization":
            continue
        spec = _spec(node)
        wait = spec.get("wait") is True
        checks = spec.get("healthChecks")
        has_checks = isinstance(checks, list) and len(checks) > 0
        if not wait and not has_checks:
            findings.append(
                Finding(
                    rule_id="GITOPS003",
                    severity=Severity.HIGH,
                    message=(
                        f"depended-on Kustomization {_render(key)} has wait!=true and no "
                        "healthChecks; dependents may proceed before workloads are healthy"
                    ),
                    path=node.path,
                    line=node.line,
                    resource=node.locator,
                    evidence=(f"wait={spec.get('wait')!r}", "healthChecks=[]"),
                )
            )
        elif wait and has_checks:
            findings.append(
                Finding(
                    rule_id="GITOPS004",
                    severity=Severity.LOW,
                    message=(
                        f"Kustomization {_render(key)} sets wait=true, so its healthChecks "
                        "entries are ignored by the Flux controller"
                    ),
                    path=node.path,
                    line=node.line,
                    resource=node.locator,
                    evidence=("wait=true", f"healthChecks={len(checks)} entries"),
                )
            )

    return findings
