"""Argo CD and cross-controller analysis for the GitOps reconciliation oracle.

Maintained by Baysöz Labs <baysozlabs@proton.me>.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from .model import Finding, Resource, Severity

__all__ = ["analyze_argo", "analyze_documents"]

_ARGO_GROUP = "argoproj.io"
_INSTANCE_LABEL = "argocd.argoproj.io/instance"
_WAVE_ANNOTATION = "argocd.argoproj.io/sync-wave"
_HOOK_ANNOTATION = "argocd.argoproj.io/hook"
_FLUX_OWNER_LABELS = (
    "kustomize.toolkit.fluxcd.io/name",
    "kustomize.toolkit.fluxcd.io/namespace",
)
_PHASE_RANK = {"PreSync": 0, "Sync": 1, "PostSync": 2}

_BUILTIN_GROUPS = frozenset(
    {
        "",
        "admissionregistration.k8s.io",
        "apiextensions.k8s.io",
        "apiregistration.k8s.io",
        "apps",
        "authentication.k8s.io",
        "authorization.k8s.io",
        "autoscaling",
        "batch",
        "certificates.k8s.io",
        "coordination.k8s.io",
        "discovery.k8s.io",
        "events.k8s.io",
        "extensions",
        "flowcontrol.apiserver.k8s.io",
        "networking.k8s.io",
        "node.k8s.io",
        "policy",
        "rbac.authorization.k8s.io",
        "scheduling.k8s.io",
        "storage.k8s.io",
    }
)


@dataclass(frozen=True, slots=True)
class _CRDReference:
    resource: Resource
    phase: int
    wave: int


def _spec(resource: Resource) -> dict[str, Any]:
    spec = resource.body.get("spec")
    return spec if isinstance(spec, dict) else {}


def _parse_wave(annotations: dict[str, str]) -> int:
    raw = annotations.get(_WAVE_ANNOTATION, "0")
    try:
        return int(str(raw).strip())
    except (TypeError, ValueError):
        return 0


def _parse_phase(annotations: dict[str, str]) -> int | None:
    raw = annotations.get(_HOOK_ANNOTATION, "")
    tokens = [token.strip() for token in str(raw).split(",") if token.strip()]
    phases = [_PHASE_RANK[token] for token in tokens if token in _PHASE_RANK]
    if not phases:
        return None if "Skip" in tokens else _PHASE_RANK["Sync"]
    return min(phases)


def _order(resource: Resource) -> tuple[int, int] | None:
    phase = _parse_phase(resource.annotations)
    if phase is None:
        return None
    return (phase, _parse_wave(resource.annotations))


def _applications(resources: list[Resource]) -> list[Resource]:
    return [
        resource
        for resource in resources
        if resource.group == _ARGO_GROUP and resource.kind == "Application" and resource.name
    ]


def _check_self_heal(apps: list[Resource]) -> list[Finding]:
    findings: list[Finding] = []
    for app in apps:
        sync_policy = _spec(app).get("syncPolicy")
        if not isinstance(sync_policy, dict):
            continue
        automated = sync_policy.get("automated")
        if not isinstance(automated, dict):
            continue
        if automated.get("selfHeal") is not True:
            findings.append(
                Finding(
                    rule_id="GITOPS006",
                    severity=Severity.MEDIUM,
                    message=(
                        f"Argo CD Application {app.locator} automates sync without selfHeal; "
                        "drift will not be corrected automatically"
                    ),
                    path=app.path,
                    line=app.line,
                    resource=app.locator,
                    evidence=("syncPolicy.automated present", "selfHeal!=true"),
                )
            )
    return findings


def _check_duplicate_identity(apps: list[Resource]) -> list[Finding]:
    groups: dict[tuple[str, str], list[Resource]] = defaultdict(list)
    for app in apps:
        groups[(app.namespace, app.name)].append(app)

    findings: list[Finding] = []
    for identity in sorted(groups):
        group = sorted(groups[identity], key=lambda item: (item.path, item.line or 0))
        if len(group) < 2:
            continue
        namespace, name = identity
        qualified = f"{namespace}/{name}" if namespace else name
        first = group[0]
        findings.append(
            Finding(
                rule_id="GITOPS009",
                severity=Severity.MEDIUM,
                message=(
                    f"duplicate Argo CD Application identity {qualified} is defined "
                    f"{len(group)} times"
                ),
                path=first.path,
                line=first.line,
                resource=first.locator,
                evidence=tuple(f"{item.path}:{item.line or 0}" for item in group),
            )
        )
    return findings


def _check_dual_ownership(resources: list[Resource]) -> list[Finding]:
    findings: list[Finding] = []
    for resource in resources:
        if _INSTANCE_LABEL not in resource.labels:
            continue
        flux_labels = [label for label in _FLUX_OWNER_LABELS if label in resource.labels]
        if not flux_labels:
            continue
        findings.append(
            Finding(
                rule_id="GITOPS005",
                severity=Severity.HIGH,
                message=(
                    f"{resource.locator} carries both Argo CD and Flux ownership labels; "
                    "two reconcilers may fight over the object"
                ),
                path=resource.path,
                line=resource.line,
                resource=resource.locator,
                evidence=tuple(
                    [f"{_INSTANCE_LABEL}={resource.labels[_INSTANCE_LABEL]}"]
                    + [f"{label}={resource.labels[label]}" for label in flux_labels]
                ),
            )
        )
    return findings


def _collect_crds(resources: list[Resource]) -> dict[tuple[str, str, str], _CRDReference]:
    crds: dict[tuple[str, str, str], _CRDReference] = {}
    for resource in resources:
        if resource.group != "apiextensions.k8s.io" or resource.kind != "CustomResourceDefinition":
            continue
        instance = resource.labels.get(_INSTANCE_LABEL)
        spec = _spec(resource)
        group = spec.get("group")
        names = spec.get("names")
        kind = names.get("kind") if isinstance(names, dict) else None
        order = _order(resource)
        if not instance or not isinstance(group, str) or not isinstance(kind, str) or order is None:
            continue
        key = (instance, group, kind)
        reference = _CRDReference(resource=resource, phase=order[0], wave=order[1])
        existing = crds.get(key)
        if existing is None or _crd_sort(reference) < _crd_sort(existing):
            crds[key] = reference
    return crds


def _crd_sort(reference: _CRDReference) -> tuple[str, int]:
    return (reference.resource.path, reference.resource.line or 0)


def _check_crd_order(resources: list[Resource]) -> list[Finding]:
    crds = _collect_crds(resources)
    if not crds:
        return []

    findings: list[Finding] = []
    for resource in resources:
        group = resource.group
        if not group or group in _BUILTIN_GROUPS:
            continue
        if resource.kind == "CustomResourceDefinition":
            continue
        instance = resource.labels.get(_INSTANCE_LABEL)
        if not instance:
            continue
        reference = crds.get((instance, group, resource.kind))
        if reference is None:
            continue
        order = _order(resource)
        if order is None:
            continue
        cr_order = (reference.phase, reference.wave)
        if order < cr_order:
            severity = Severity.CRITICAL
            verdict = "before"
        elif order == cr_order:
            severity = Severity.MEDIUM
            verdict = "in the same phase and wave as"
        else:
            continue
        findings.append(
            Finding(
                rule_id="GITOPS007",
                severity=severity,
                message=(
                    f"{resource.locator} is applied {verdict} its CustomResourceDefinition "
                    f"{reference.resource.locator} (phase/wave {order} vs {cr_order})"
                ),
                path=resource.path,
                line=resource.line,
                resource=resource.locator,
                evidence=(
                    f"custom-resource={resource.path}:{resource.line or 0} order={order}",
                    (
                        f"crd={reference.resource.path}:{reference.resource.line or 0} "
                        f"order={cr_order}"
                    ),
                ),
            )
        )

    return findings


def _check_application_sets(resources: list[Resource]) -> list[Finding]:
    findings: list[Finding] = []
    for resource in resources:
        if resource.group != _ARGO_GROUP or resource.kind != "ApplicationSet":
            continue
        spec = _spec(resource)
        template = spec.get("template")
        metadata = template.get("metadata") if isinstance(template, dict) else None
        name = metadata.get("name") if isinstance(metadata, dict) else None
        generators = spec.get("generators")
        if not isinstance(generators, list) or not generators:
            continue
        if not isinstance(name, str) or not name:
            findings.append(
                Finding(
                    rule_id="GITOPS008",
                    severity=Severity.HIGH,
                    message=(
                        f"ApplicationSet {resource.locator} has no template.metadata.name; "
                        "generated Applications cannot be uniquely identified"
                    ),
                    path=resource.path,
                    line=resource.line,
                    resource=resource.locator,
                    evidence=("template.metadata.name is missing",),
                )
            )
            continue
        if "{{" in name:
            continue
        for generator in generators:
            if not isinstance(generator, dict):
                continue
            list_generator = generator.get("list")
            if not isinstance(list_generator, dict):
                continue
            elements = list_generator.get("elements")
            if not isinstance(elements, list) or len(elements) < 2:
                continue
            findings.append(
                Finding(
                    rule_id="GITOPS008",
                    severity=Severity.HIGH,
                    message=(
                        f"ApplicationSet {resource.locator} list generator yields "
                        f"{len(elements)} elements but the template name '{name}' is constant; "
                        "every generated Application collides"
                    ),
                    path=resource.path,
                    line=resource.line,
                    resource=resource.locator,
                    evidence=(f"elements={len(elements)}", f"template.metadata.name={name}"),
                )
            )
    return findings


def analyze_argo(resources: list[Resource]) -> list[Finding]:
    """Run GITOPS006, GITOPS007, GITOPS008, and GITOPS009."""
    apps = _applications(resources)
    findings: list[Finding] = []
    findings.extend(_check_self_heal(apps))
    findings.extend(_check_crd_order(resources))
    findings.extend(_check_application_sets(resources))
    findings.extend(_check_duplicate_identity(apps))
    return findings


def analyze_documents(resources: list[Resource]) -> list[Finding]:
    """Run the cross-controller ownership rule (GITOPS005)."""
    return _check_dual_ownership(resources)
