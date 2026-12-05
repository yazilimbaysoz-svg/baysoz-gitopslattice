# Market Research — GitOps Reconciliation Assurance (2026–2027)

Maintained by **Baysöz Labs** (`baysozlabs@proton.me`). This document explains why
`baysoz-gitopslattice` exists, what the live ecosystem is missing, and why the
selected scope is a production gap rather than a toy utility.

## 1. Executive summary

Kubernetes delivery has consolidated around two CNCF-graduated GitOps control
planes: **Argo CD** and **Flux**. Both reconcile desired state from Git, both
expose dependency and ordering primitives, and both are now used together during
migrations and multi-tenant platform splits. Yet the ecosystem still lacks a
*deterministic, offline, CI-native oracle* for the **reconciliation graph itself**:
the cycles, readiness gaps, ordering hazards, ownership conflicts, and generator
collisions that make a GitOps repository internally inconsistent before anything
ever reaches a cluster.

`baysoz-gitopslattice` fills that gap. It parses repository YAML offline, models
Flux `dependsOn` graphs and Argo CD sync ordering, and emits deterministic text,
JSON, and SARIF 2.1.0 with a configurable CI failure threshold. It requires no
cluster, no credentials, no network calls, and no local model.

## 2. Method and evidence base

Research was performed on 2026-12-05 (UTC) from a clean CI runner:

1. **Inventory of the existing portfolio** — `/home/runner/work/_temp/existing-repos.json`
   contains 80 repositories. A keyword sweep found **zero** repositories covering
   GitOps reconciliation (`gitops`, `argo`, `flux`, `kustom` all return no matches).
   Adjacent repositories exist (`baysoz-composelattice`, `baysoz-routegate`,
   `baysoz-crdlattice`) but none models cross-controller reconciliation graphs.
2. **Live GitHub search** — `gh search repos` and `gh search issues` were issued for
   Kubernetes platform, Argo CD, Flux, and manifest-policy topics. The first pass
   returned high-signal results (Kubernetes, Trivy, k9s, Terraform enhancement
   threads about targeting and module overrides). Subsequent queries hit the
   authenticated search API limit (`HTTP 403: API rate limit exceeded`, request IDs
   `E3C7:3BD813` / `E3C8:3ED14`), which is recorded here rather than hidden. The
   live-search signal is therefore supplemented with primary vendor documentation.
3. **Primary semantics** — Flux Kustomization semantics were verified against the
   official Flux documentation: `dependsOn` requires the dependency to be `Ready`;
   circular dependencies "must be avoided, otherwise the interdependent
   Kustomizations will never be applied"; `wait: true` performs health checks for
   all resources and **ignores** `.spec.healthChecks`; health checks participate in
   dependency gating when `wait` is false. Argo CD sync-wave semantics were verified
   against the official documentation: ordering is phase → wave (lowest first) →
   kind → name, with custom resources sorted after built-ins and a 2-second
   inter-wave delay; hooks participate in phases (`PreSync`, `Sync`, `PostSync`).

## 3. Ecosystem pain points (2026–2027)

### 3.1 Dependency deadlocks are a documented but unguarded failure class

Flux documents that `dependsOn` cycles cause Kustomizations to *never* be applied.
In a 50–500 application platform this is a silent, total deployment freeze that
manifests as permanently `Progressing` resources. `flux build` renders manifests;
`flux tree` prints an existing runtime tree; neither fails a pull request for a
static cycle in the desired-state graph.

### 3.2 Readiness gating is easy to believe you configured when you did not

Flux only includes health checks in dependency gating when `wait: true` or
`.spec.healthChecks` is non-empty. Teams frequently write `dependsOn` and assume
workload health is enforced, while the controller only waits for the dependency's
last apply condition. Conversely, `wait: true` silently *ignores* an explicit
`healthChecks` list, creating dead configuration that looks intentional. Both are
reviewable offline.

### 3.3 Sync-wave ordering hazards around CRDs

Argo CD orders by phase, then wave, then kind. A custom resource placed in an
earlier wave than its `CustomResourceDefinition` is applied before the API exists;
a same-wave placement relies on kind ordering and CRD establishment timing that is
not guaranteed on every cluster. Platform teams routinely learn this only during a
bootstrap of a fresh cluster.

### 3.4 ApplicationSet collisions silently overwrite tenants

A `list` generator with multiple elements and a constant `template.metadata.name`
produces multiple Applications with the same identity. The conflict is fully
static and fully preventable, but a rendered manifest linter does not evaluate
generator cardinality.

### 3.5 Dual ownership during Argo CD ↔ Flux migrations

Migrations frequently leave objects carrying both `argocd.argoproj.io/instance`
and Flux `kustomize.toolkit.fluxcd.io/name` ownership labels. Two reconcilers then
fight over the same object, producing drift loops. No mainstream linter correlates
the two controllers' ownership conventions.

### 3.6 Drift detection without self-healing

Argo CD `syncPolicy.automated` without `selfHeal: true` detects drift but never
corrects it. This is often an intentional escape hatch, but it is also a common
copy-paste regression. A policy-aware oracle can surface it consistently.

## 4. Competitive landscape and the gap

| Tool | Primary job | Covers reconciliation graph? | Offline + deterministic? | SARIF? |
| --- | --- | --- | --- | --- |
| `kubectl` / `kubeconform` | Schema validation | No | Yes | Partial |
| `kube-linter` / `kube-score` | Manifest best practices | No | Yes | No |
| `conftest` / OPA | Policy as code | Only with custom Rego | Yes | Partial |
| Kyverno CLI | Admission policy testing | No | Yes | No |
| `argocd app diff` | Live drift | No (needs cluster) | No | No |
| `flux build` / `flux tree` | Render/runtime tree | No static cycle gate | Partial | No |
| `helm template` | Chart rendering | No | Yes | No |
| **baysoz-gitopslattice** | **Reconciliation-graph conformance** | **Yes** | **Yes** | **Yes** |

The gap is not "another YAML linter." It is a **graph and ordering oracle** that
treats GitOps control-plane objects as a system: dependency edges, readiness
semantics, phase/wave order, generator cardinality, and cross-controller
ownership. That is the differentiating capability.

## 5. Why this portfolio needs it

The existing Baysöz Labs catalog is deliberately deep in offline conformance
oracles for networking, identity, telemetry, supply chain, and policy. GitOps is
the delivery layer that *binds those systems together*; it is the one major
platform domain with no coverage across 80 repositories. `baysoz-gitopslattice`
closes that gap without duplicating `baysoz-crdlattice` (CRD schema/version
safety), `baysoz-composelattice` (Compose dependency/readiness), or
`baysoz-routegate` (Gateway API routing precedence).

## 6. Target users and jobs to be done

- **Platform engineering teams** standardising Argo CD or Flux across dozens of
  clusters.
- **SRE / release engineering** gating GitOps pull requests before merge.
- **Migration teams** running Argo CD and Flux side by side.
- **Security and compliance** teams that need deterministic SARIF evidence in the
  code-scanning tab.

Jobs:

1. "Fail the PR when the GitOps graph is cyclic or ungated."
2. "Show me exactly which phase/wave applies a CR before its CRD."
3. "Prove that two reconcilers are not fighting over an object."
4. "Produce machine-readable evidence with zero network access."

## 7. Success criteria

- A single static scan of a repository returns a deterministic, sorted report in
  under a few seconds for thousands of documents.
- Every finding is explainable from public vendor semantics, with no heuristics
  that require cluster access.
- The same input always produces byte-identical JSON and SARIF.
- CI can gate on a configurable severity while allowing documented waivers via
  `--fail-on none` / `--no-dangling` for multi-repo corpora.

## 8. Risks and mitigations

| Risk | Mitigation |
| --- | --- |
| Cross-repository `dependsOn` references look dangling | `--no-dangling` opt-out; rule is medium severity |
| CRD/CR ordering depends on Argo kind sorting | Same-wave case is medium, earlier-wave case is critical |
| Generator semantics are richer than `list` | Only statically decidable cases are reported; no speculation |
| YAML is templated by Helm/Kustomize before commit | Tool operates on rendered manifests; documented explicitly |

## 9. References

- Flux Kustomization API and semantics: <https://fluxcd.io/flux/components/kustomize/kustomizations/>
- Flux Kustomize controller API reference: <https://fluxcd.io/flux/components/kustomize/api/v1/>
- Argo CD sync phases and waves: <https://argo-cd.readthedocs.io/en/stable/user-guide/sync-waves/>
- Argo CD ApplicationSet generators: <https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators/>
- Argo CD resource tracking / instance label: <https://argo-cd.readthedocs.io/en/stable/user-guide/resource_tracking/>
- CNCF project maturity: <https://www.cncf.io/projects/>

> Evidence note: live `gh search` results were partially rate-limited during this
> research window. The limitation and request identifiers are disclosed above so
> that the justification can be reproduced and audited rather than overstated.
