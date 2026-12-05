# Architecture — baysoz-gitopslattice

Maintained by **Baysöz Labs** (`baysozlabs@proton.me`). This document describes the
internal design of the offline GitOps reconciliation oracle.

## 1. Design principles

1. **Offline by construction** — no network sockets, no Kubernetes clients, no
   credentials, no local models. Input is files or stdin; output is text, JSON, or
   SARIF on stdout.
2. **Deterministic** — every collection is sorted before rendering; findings are
   de-duplicated and ordered by `(path, line, rule_id, message)`. Two runs over the
   same bytes produce identical output.
3. **Explainable** — each finding carries a stable rule ID, severity, locator, and
   evidence strings derived from the parsed document, never from guesswork.
4. **Composable** — the library API (`load_*`, `run_rules`, `to_sarif`) is usable
   without the CLI, and the CLI is a thin adapter over that API.
5. **Minimal dependency surface** — the only runtime dependency is `PyYAML`.

## 2. Package layout

```text
src/baysoz_gitopslattice/
├── __init__.py      Version, author, and package metadata
├── __main__.py      `python -m baysoz_gitopslattice` entry point
├── model.py         Resource, Finding, Severity, ScanResult
├── catalog.py       Rule metadata for SARIF/JSON (single source of truth)
├── loader.py        Path expansion and multi-document YAML normalization
├── graph.py         Flux dependsOn graph, cycle detection, readiness rules
├── argo.py          Argo CD sync order, ApplicationSet, ownership rules
├── rules.py         Orchestration + deterministic de-duplication
├── sarif.py         SARIF 2.1.0 serializer
├── report.py        Text and JSON serializers
└── cli.py           Argument parsing, exit codes, stdio wiring
```

## 3. Data flow

```text
paths / stdin
     │
     ▼
loader.iter_yaml_files ──► sorted *.yaml / *.yml
     │
     ▼
loader.parse_documents ──► Resource[] + document count
     │                    (apiVersion, kind, metadata, labels, annotations, line)
     ▼
rules.run_rules
     ├── graph.analyze_dependencies  (GITOPS001–004)
     ├── argo.analyze_argo           (GITOPS006–009)
     └── argo.analyze_documents      (GITOPS005)
     │
     ▼
ScanResult (de-duplicated, stable)
     │
     ├── report.render_text  ──► terminal / logs
     ├── report.render_json  ──► dashboards / automation
     └── sarif.to_sarif      ──► GitHub code scanning / CI security tab
```

## 4. Normalization model

Every Kubernetes document becomes a `Resource`:

| Field | Source |
| --- | --- |
| `api_version` | `apiVersion` (required) |
| `kind` | `kind` (required) |
| `name` | `metadata.name`, else `metadata.generateName` |
| `namespace` | `metadata.namespace`, else `""` (cluster-scoped) |
| `labels` / `annotations` | Stringified maps |
| `line` | YAML node start mark |
| `group` | Derived from `apiVersion` before `/` |

Documents without `apiVersion` and `kind`, or that are not mappings, are counted
but ignored. Invalid YAML aborts the scan with exit code `2`.

## 5. Rule semantics

### GITOPS001 — Flux dependency cycle (critical)

Nodes are Flux `Kustomization` (`kustomize.toolkit.fluxcd.io/*`) and `HelmRelease`
(`helm.toolkit.fluxcd.io/*`) objects. Edges are `spec.dependsOn[]` entries resolved
to `(kind, namespace, name)`; an omitted dependency namespace defaults to the
source namespace. A colour-marked iterative-depth DFS finds cycles; each cycle is
rotated to its lexicographically smallest form and reported once. This mirrors the
Flux warning that circular dependencies are never applied.

### GITOPS002 — Dangling dependency (medium)

A `dependsOn` target that is absent from the scanned corpus. Disabled with
`--no-dangling` for multi-repository corpora where dependencies live elsewhere.

### GITOPS003 — Missing readiness gate (high)

A depended-upon **Kustomization** whose `spec.wait` is not `true` and whose
`spec.healthChecks` is empty. Flux only includes health in dependency gating when
one of those conditions is satisfied, so dependents can proceed before workloads
are healthy.

### GITOPS004 — Ignored health checks (low)

A Kustomization with `wait: true` and a non-empty `healthChecks` list. Flux
explicitly ignores `healthChecks` when `wait` is true; the entries are dead
configuration.

### GITOPS005 — Dual ownership (high)

Any object carrying both `argocd.argoproj.io/instance` and a Flux ownership label
(`kustomize.toolkit.fluxcd.io/name` or `.../namespace`). Two reconcilers may fight
over the same object.

### GITOPS006 — Automated sync without self-heal (medium)

An Argo CD `Application` with `spec.syncPolicy.automated` present and
`selfHeal != true`. Drift is detected but not corrected.

### GITOPS007 — Custom resource before its definition (critical / medium)

For Argo CD instance-labelled objects, the oracle resolves a custom resource to its
`CustomResourceDefinition` by `(instance, spec.group, spec.names.kind)`. Ordering
is `(phase_rank, wave)` where `PreSync=0`, `Sync=1`, `PostSync=2`. A custom
resource ordered strictly earlier than its CRD is **critical**; the same phase and
wave is **medium** (kind ordering may save it, but CRD establishment is not
guaranteed). Built-in API groups are excluded.

### GITOPS008 — ApplicationSet name collision (high)

An `ApplicationSet` with a `list` generator of two or more elements and a
`template.metadata.name` that contains no `{{` template expression. Every generated
Application resolves to the same identity. A missing template name is also flagged.

### GITOPS009 — Duplicate Application identity (medium)

Two or more Argo CD `Application` documents with the same `(namespace, name)`.

## 6. Output contracts

- **Text** — banner, version, scan counts, per-severity counts, gate status, then
  findings ordered deterministically.
- **JSON** — `tool`, `version`, `author`, `license`, `scanned`, `summary`,
  `findings[]`. Fields are stable and machine-consumable.
- **SARIF 2.1.0** — `tool.driver` carries `name`, `version`, `organization`
  (`Baysöz Labs <baysozlabs@proton.me>`), `informationUri`, and the full rule
  catalog. Each result has `ruleId`, a correct `ruleIndex`, a level, a message, a
  physical location, and evidence properties.

## 7. Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Scan completed and no finding reached the `--fail-on` threshold |
| `1` | At least one finding reached the `--fail-on` threshold |
| `2` | Input error (missing path, unreadable file, invalid YAML) |

`--fail-on none` disables the gate entirely. The default threshold is `high`.

## 8. Security posture

- No shell execution, no dynamic imports, no `eval`, no deserialization beyond
  `yaml.safe_load_all`.
- File reads use explicit UTF-8 decoding; directories skip `.git` metadata.
- No secrets are logged, and the tool never prints document bodies.
- Static analysis runs with `ruff` (`E,F,W,S,B`) and `semgrep --config p/default`.

## 9. Extending the oracle

1. Add a `Rule` entry to `catalog.py` with a stable ID and severity.
2. Implement the check in `graph.py` or `argo.py`, returning `Finding` objects.
3. Register the check in `rules.run_rules`.
4. Add unit tests and an adversarial fixture; keep every output sorted.
5. Re-run the full quality gate and the tribunal checklist before release.
