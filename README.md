# baysoz-gitopslattice

**Offline GitOps reconciliation-graph oracle for Argo CD and Flux.**

[![CI](https://github.com/yazilimbaysoz-svg/baysoz-gitopslattice/actions/workflows/ci.yml/badge.svg)](https://github.com/yazilimbaysoz-svg/baysoz-gitopslattice/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.13%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![SARIF](https://img.shields.io/badge/report-SARIF%202.1.0-orange)
![Offline](https://img.shields.io/badge/network-none-critical)
![Maintained by Baysöz Labs](https://img.shields.io/badge/maintained%20by-Bays%C3%B6z%20Labs-8a2be2)

Maintained by **Baysöz Labs** · [baysozlabs@proton.me](mailto:baysozlabs@proton.me)

`baysoz-gitopslattice` statically models Argo CD and Flux control-plane manifests
as a **reconciliation graph** and fails CI when that graph is internally
inconsistent — dependency cycles, missing readiness gates, CRD/CR ordering
hazards, generator collisions, duplicate identities, and dual ownership. It is
fully offline, deterministic, and emits text, JSON, and SARIF 2.1.0.

## Why this exists

GitOps controllers happily accept a repository that can never converge. A Flux
`dependsOn` cycle freezes a dependency chain forever. A Kustomization without a
readiness gate lets dependents race ahead of unhealthy workloads. A custom
resource in an earlier sync wave than its CRD fails on a fresh cluster. An
ApplicationSet with a constant template name silently overwrites tenants. Two
reconcilers can own the same object during a migration and fight indefinitely.

Rendered-manifest linters do not model these cross-object semantics. This project
does — with zero cluster access, zero credentials, and zero network calls.

## Install

```sh
# From a clone (recommended while the project is young)
uv venv
uv pip install -e .

# From PyPI once published
uv pip install baysoz-gitopslattice
```

Requires Python 3.13+ and `PyYAML`. The CLI entry point is `gitopslattice`.

## Quick start

```sh
# Scan a repository or a directory of rendered manifests
gitopslattice ./clusters/production

# Fail CI only on high/critical findings (default)
gitopslattice . --fail-on high

# Emit SARIF for GitHub code scanning
gitopslattice . --format sarif > gitopslattice.sarif

# Machine-readable JSON
gitopslattice . --format json > gitopslattice.json

# Scan stdin (single or multi-document YAML)
kubectl kustomize ./apps | gitopslattice - --format text
```

### Flags

| Flag | Default | Description |
| --- | --- | --- |
| `PATH ...` | `.` | Files or directories to scan; `-` reads stdin |
| `--format` | `text` | `text`, `json`, or `sarif` |
| `--fail-on` | `high` | `critical`, `high`, `medium`, `low`, or `none` |
| `--no-dangling` | off | Disable GITOPS002 for multi-repo corpora |
| `--version` | — | Print version and Baysöz Labs attribution |
| `--help` | — | Print usage and attribution |

### Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Clean, or no finding reached the configured threshold |
| `1` | At least one finding reached the configured threshold |
| `2` | Input error (missing path, unreadable file, invalid YAML) |

## Rules

| ID | Severity | What it proves |
| --- | --- | --- |
| `GITOPS001` | critical | Flux `dependsOn` cycle — the chain can never converge |
| `GITOPS002` | medium | `dependsOn` target absent from the scanned corpus |
| `GITOPS003` | high | Depended-on Kustomization lacks `wait`/`healthChecks` readiness gating |
| `GITOPS004` | low | `wait: true` makes explicit `healthChecks` dead configuration |
| `GITOPS005` | high | Object carries both Argo CD and Flux ownership labels |
| `GITOPS006` | medium | Argo CD automated sync without `selfHeal` |
| `GITOPS007` | critical/medium | Custom resource ordered before or in the same wave as its CRD |
| `GITOPS008` | high | ApplicationSet list generator + constant template name collision |
| `GITOPS009` | medium | Duplicate Argo CD Application `(namespace, name)` identity |

Semantics are grounded in the official Flux and Argo CD documentation; see
[`docs/MARKET_RESEARCH.md`](docs/MARKET_RESEARCH.md) and
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Real CLI output

`gitopslattice --version`:

```text
gitopslattice 1.0.0 — Baysöz Labs <baysozlabs@proton.me>
```

`gitopslattice --help`:

```text
usage: gitopslattice [-h] [--format {text,json,sarif}]
                     [--fail-on {critical,high,medium,low,none}]
                     [--no-dangling] [--version]
                     [PATH ...]

Offline GitOps reconciliation-graph oracle for Argo CD and Flux. Detects dependency cycles, readiness gaps, dual ownership, and sync-order hazards with deterministic text, JSON, and SARIF output. Baysöz Labs <baysozlabs@proton.me>

positional arguments:
  PATH                  YAML file or directory to scan; use '-' to read from
                        stdin

options:
  -h, --help            show this help message and exit
  --format {text,json,sarif}
                        output format (default: text)
  --fail-on {critical,high,medium,low,none}
                        exit non-zero when a finding reaches this severity
                        (default: high)
  --no-dangling         disable GITOPS002 dangling dependsOn checks for multi-
                        repo corpora
  --version             show program's version number and exit

Maintained by Baysöz Labs <baysozlabs@proton.me> | https://github.com/yazilimbaysoz-svg/baysoz-gitopslattice
```

`gitopslattice tests/fixtures/adversarial.yaml --fail-on none`:

```text
GitOps Reconciliation Oracle — Baysöz Labs <baysozlabs@proton.me>
Version: 1.0.0 | License: MIT | https://github.com/yazilimbaysoz-svg/baysoz-gitopslattice

Scanned: 1 file(s), 12 YAML document(s)
Findings: 9 (critical=2, high=3, medium=3, low=1, info=0)
Worst severity: critical | Gate (fail-on=none): PASS

[CRITICAL] GITOPS001 tests/fixtures/adversarial.yaml:2
  resource: Kustomization/flux-system/cycle-a
  Flux dependency cycle detected: Kustomization/flux-system/cycle-a -> Kustomization/flux-system/cycle-b -> Kustomization/flux-system/cycle-a
  evidence: Kustomization/flux-system/cycle-a
  evidence: Kustomization/flux-system/cycle-b
  evidence: Kustomization/flux-system/cycle-a

[HIGH] GITOPS003 tests/fixtures/adversarial.yaml:32
  resource: Kustomization/flux-system/no-gate
  depended-on Kustomization Kustomization/flux-system/no-gate has wait!=true and no healthChecks; dependents may proceed before workloads are healthy
  evidence: wait=False
  evidence: healthChecks=[]

[LOW] GITOPS004 tests/fixtures/adversarial.yaml:59
  resource: Kustomization/flux-system/dead-checks
  Kustomization Kustomization/flux-system/dead-checks sets wait=true, so its healthChecks entries are ignored by the Flux controller
  evidence: wait=true
  evidence: healthChecks=1 entries

[HIGH] GITOPS005 tests/fixtures/adversarial.yaml:91
  resource: ConfigMap/default/shared-config
  ConfigMap/default/shared-config carries both Argo CD and Flux ownership labels; two reconcilers may fight over the object
  evidence: argocd.argoproj.io/instance=legacy-app
  evidence: kustomize.toolkit.fluxcd.io/name=flux-system
  evidence: kustomize.toolkit.fluxcd.io/namespace=flux-system

[MEDIUM] GITOPS006 tests/fixtures/adversarial.yaml:103
  resource: Application/argocd/payments
  Argo CD Application Application/argocd/payments automates sync without selfHeal; drift will not be corrected automatically
  evidence: syncPolicy.automated present
  evidence: selfHeal!=true

[MEDIUM] GITOPS009 tests/fixtures/adversarial.yaml:103
  resource: Application/argocd/payments
  duplicate Argo CD Application identity argocd/payments is defined 2 times
  evidence: tests/fixtures/adversarial.yaml:103
  evidence: tests/fixtures/adversarial.yaml:117

[MEDIUM] GITOPS006 tests/fixtures/adversarial.yaml:117
  resource: Application/argocd/payments
  Argo CD Application Application/argocd/payments automates sync without selfHeal; drift will not be corrected automatically
  evidence: syncPolicy.automated present
  evidence: selfHeal!=true

[HIGH] GITOPS008 tests/fixtures/adversarial.yaml:131
  resource: ApplicationSet/argocd/tenants
  ApplicationSet ApplicationSet/argocd/tenants list generator yields 2 elements but the template name 'tenant' is constant; every generated Application collides
  evidence: elements=2
  evidence: template.metadata.name=tenant

[CRITICAL] GITOPS007 tests/fixtures/adversarial.yaml:167
  resource: Widget/default/premature
  Widget/default/premature is applied before its CustomResourceDefinition CustomResourceDefinition/widgets.example.com (phase/wave (1, 0) vs (1, 5))
  evidence: custom-resource=tests/fixtures/adversarial.yaml:167 order=(1, 0)
  evidence: crd=tests/fixtures/adversarial.yaml:148 order=(1, 5)
```

The same run with the default `--fail-on high` exits with code `1`.

## Architecture

```text
paths / stdin
     │
     ▼
loader ──► sorted YAML files ──► Resource[] (kind, name, ns, labels, annotations, line)
     │
     ▼
rules
 ├── graph: Flux dependsOn graph, cycles, dangling refs, readiness gates
 ├── argo : Argo sync order, ApplicationSet cardinality, duplicate identities
 └── cross: Argo CD ↔ Flux dual ownership
     │
     ▼
ScanResult ──► text | JSON | SARIF 2.1.0
```

The runtime dependency surface is intentionally tiny (`PyYAML` only). The library
is importable (`load_paths`, `run_rules`, `to_sarif`) and the CLI is a thin adapter
over it. Full design notes live in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Development and quality gates

```sh
uv venv
uv pip install -e .
uv pip install pytest
uv run pytest -q
uv run ruff check --select E,F,W,S,B .
semgrep --config p/default --error .
```

All four gates must report zero failures/findings before release. The test suite
covers loader normalization, every rule's positive and negative cases, CLI exit
codes, stdin, determinism, JSON validity, and SARIF indexing/locations.

## Security

The tool is offline by construction: no network, no cluster client, no dynamic
execution, no secret logging. See [`SECURITY.md`](SECURITY.md) for the threat model
and the private reporting address (`baysozlabs@proton.me`).

## Documentation

- [`docs/MARKET_RESEARCH.md`](docs/MARKET_RESEARCH.md) — ecosystem justification
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — internal design and rule semantics
- [`PLAN.md`](PLAN.md) — release scope and roadmap
- [`CHANGELOG.md`](CHANGELOG.md) — version history
- [`SECURITY.md`](SECURITY.md) — security policy

## License

MIT © 2026 **Baysöz Labs** <baysozlabs@proton.me>. See [`LICENSE`](LICENSE).
