"""Tests for the Baysöz Labs GitOps reconciliation oracle (baysozlabs@proton.me)."""

from __future__ import annotations

import textwrap

from baysoz_gitopslattice.argo import analyze_argo, analyze_documents
from baysoz_gitopslattice.loader import parse_documents


def _resources(body: str):
    resources, _ = parse_documents(textwrap.dedent(body), "inline.yaml")
    return resources


def _rule_ids(findings) -> list[str]:
    return [finding.rule_id for finding in findings]


def _application(name: str, namespace: str, automated: str) -> str:
    return f"""
    apiVersion: argoproj.io/v1alpha1
    kind: Application
    metadata:
      name: {name}
      namespace: {namespace}
    spec:
      project: default
      syncPolicy:
        automated:
{textwrap.indent(textwrap.dedent(automated).strip("\n"), "          ")}
    """


def test_automated_sync_without_self_heal_is_flagged() -> None:
    resources = _resources(_application("payments", "argocd", "prune: true"))
    findings = analyze_argo(resources)
    assert "GITOPS006" in _rule_ids(findings)


def test_automated_sync_with_self_heal_is_clean() -> None:
    resources = _resources(_application("payments", "argocd", "prune: true\nselfHeal: true"))
    assert "GITOPS006" not in _rule_ids(analyze_argo(resources))


def test_manual_sync_is_not_flagged() -> None:
    resources = _resources(
        """
        apiVersion: argoproj.io/v1alpha1
        kind: Application
        metadata:
          name: payments
          namespace: argocd
        spec:
          project: default
          syncPolicy: {}
        """
    )
    assert "GITOPS006" not in _rule_ids(analyze_argo(resources))


def test_duplicate_application_identity() -> None:
    resources = _resources(
        _application("payments", "argocd", "selfHeal: true")
        + "---"
        + _application("payments", "argocd", "selfHeal: true")
    )
    findings = analyze_argo(resources)
    duplicates = [finding for finding in findings if finding.rule_id == "GITOPS009"]
    assert len(duplicates) == 1
    assert duplicates[0].severity.value == "medium"


def test_same_name_in_different_namespaces_is_not_a_duplicate() -> None:
    resources = _resources(
        _application("payments", "argocd", "selfHeal: true")
        + "---"
        + _application("payments", "team-b", "selfHeal: true")
    )
    assert "GITOPS009" not in _rule_ids(analyze_argo(resources))


def test_dual_ownership_labels_are_flagged() -> None:
    resources = _resources(
        """
        apiVersion: v1
        kind: ConfigMap
        metadata:
          name: shared
          namespace: default
          labels:
            argocd.argoproj.io/instance: legacy
            kustomize.toolkit.fluxcd.io/name: flux-system
        data:
          mode: prod
        """
    )
    findings = analyze_documents(resources)
    assert _rule_ids(findings) == ["GITOPS005"]
    assert findings[0].severity.value == "high"


def test_single_owner_is_not_flagged() -> None:
    resources = _resources(
        """
        apiVersion: v1
        kind: ConfigMap
        metadata:
          name: argo-owned
          labels:
            argocd.argoproj.io/instance: legacy
        ---
        apiVersion: v1
        kind: ConfigMap
        metadata:
          name: flux-owned
          labels:
            kustomize.toolkit.fluxcd.io/name: flux-system
        """
    )
    assert analyze_documents(resources) == []


def _crd(wave: str, instance: str = "crd-order") -> str:
    return f"""
    apiVersion: apiextensions.k8s.io/v1
    kind: CustomResourceDefinition
    metadata:
      name: widgets.example.com
      labels:
        argocd.argoproj.io/instance: {instance}
      annotations:
        argocd.argoproj.io/sync-wave: "{wave}"
    spec:
      group: example.com
      names:
        kind: Widget
        plural: widgets
      scope: Namespaced
      versions:
        - name: v1
          served: true
          storage: true
    """


def _custom_resource(wave: str, instance: str = "crd-order", extra: str = "") -> str:
    return f"""
    apiVersion: example.com/v1
    kind: Widget
    metadata:
      name: widget
      namespace: default
      labels:
        argocd.argoproj.io/instance: {instance}
      annotations:
        argocd.argoproj.io/sync-wave: "{wave}"
{textwrap.indent(textwrap.dedent(extra).strip(chr(10)), "        ") if extra else ""}
    spec:
      size: small
    """


def test_custom_resource_before_crd_is_critical() -> None:
    resources = _resources(_crd("5") + "---" + _custom_resource("0"))
    findings = analyze_argo(resources)
    violations = [finding for finding in findings if finding.rule_id == "GITOPS007"]
    assert len(violations) == 1
    assert violations[0].severity.value == "critical"


def test_custom_resource_in_same_wave_is_medium() -> None:
    resources = _resources(_crd("0") + "---" + _custom_resource("0"))
    findings = analyze_argo(resources)
    violations = [finding for finding in findings if finding.rule_id == "GITOPS007"]
    assert len(violations) == 1
    assert violations[0].severity.value == "medium"


def test_custom_resource_after_crd_is_clean() -> None:
    resources = _resources(_crd("0") + "---" + _custom_resource("6"))
    assert "GITOPS007" not in _rule_ids(analyze_argo(resources))


def test_crd_without_instance_label_is_ignored() -> None:
    resources = _resources(_crd("5", instance="other") + "---" + _custom_resource("0"))
    assert "GITOPS007" not in _rule_ids(analyze_argo(resources))


def test_presync_hook_ordering_is_accounted_for() -> None:
    resources = _resources(
        _crd("0")
        + "---"
        + _custom_resource("9", extra='argocd.argoproj.io/hook: PreSync')
    )
    findings = analyze_argo(resources)
    assert "GITOPS007" in _rule_ids(findings)


def test_builtin_group_is_not_treated_as_custom_resource() -> None:
    resources = _resources(
        _crd("5")
        + "---"
        + """
        apiVersion: apps/v1
        kind: Deployment
        metadata:
          name: web
          labels:
            argocd.argoproj.io/instance: crd-order
          annotations:
            argocd.argoproj.io/sync-wave: "0"
        spec:
          selector:
            matchLabels:
              app: web
          template:
            metadata:
              labels:
                app: web
            spec:
              containers:
                - name: web
                  image: nginx:1.27
        """
    )
    assert "GITOPS007" not in _rule_ids(analyze_argo(resources))


def _application_set(name: str, elements: int, template_name: str | None) -> str:
    items = "\n".join(f"              - team: team-{index}" for index in range(elements))
    metadata = f'\n          name: "{template_name}"' if template_name is not None else ""
    return f"""
    apiVersion: argoproj.io/v1alpha1
    kind: ApplicationSet
    metadata:
      name: {name}
      namespace: argocd
    spec:
      generators:
        - list:
            elements:
{items}
      template:
        metadata:{metadata}
        spec:
          project: default
    """


def test_constant_application_set_name_collides() -> None:
    resources = _resources(_application_set("tenants", 2, "tenant"))
    findings = analyze_argo(resources)
    collisions = [finding for finding in findings if finding.rule_id == "GITOPS008"]
    assert len(collisions) == 1
    assert collisions[0].severity.value == "high"


def test_templated_application_set_name_is_clean() -> None:
    resources = _resources(_application_set("tenants", 2, "{{.team}}-app"))
    assert "GITOPS008" not in _rule_ids(analyze_argo(resources))


def test_single_element_constant_name_is_clean() -> None:
    resources = _resources(_application_set("tenants", 1, "tenant"))
    assert "GITOPS008" not in _rule_ids(analyze_argo(resources))


def test_missing_application_set_template_name_is_flagged() -> None:
    resources = _resources(_application_set("tenants", 2, None))
    assert "GITOPS008" in _rule_ids(analyze_argo(resources))


def test_skipped_custom_resource_is_not_order_checked() -> None:
    resources = _resources(
        _crd("5")
        + "---"
        + _custom_resource("0", extra="argocd.argoproj.io/hook: Skip")
    )
    assert "GITOPS007" not in _rule_ids(analyze_argo(resources))
