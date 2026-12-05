# PLAN — baysoz-gitopslattice

Maintained by **Baysöz Labs** (`baysozlabs@proton.me`). This plan tracks the
release scope, the quality gates, and the post-1.0 roadmap.

## 1. Mission

Ship a deterministic, offline reconciliation-graph oracle that fails GitOps pull
requests for cycles, readiness gaps, ordering hazards, generator collisions, and
dual ownership before anything reaches a cluster.

## 2. Release 1.0 scope (complete)

- [x] Offline multi-document YAML loader with line attribution.
- [x] Flux `dependsOn` graph and cycle detection (GITOPS001).
- [x] Dangling dependency detection with `--no-dangling` opt-out (GITOPS002).
- [x] Readiness-gating analysis for `wait` and `healthChecks` (GITOPS003/004).
- [x] Cross-controller dual-ownership detection (GITOPS005).
- [x] Argo CD automated-sync self-heal analysis (GITOPS006).
- [x] Argo CD CRD/custom-resource phase and wave ordering (GITOPS007).
- [x] ApplicationSet constant-name collision detection (GITOPS008).
- [x] Duplicate Application identity detection (GITOPS009).
- [x] Deterministic text, JSON, and SARIF 2.1.0 output.
- [x] Configurable `--fail-on` threshold and stdin support.
- [x] MIT license, enterprise documentation, and CI workflow.
- [x] Full test suite, `ruff`, `semgrep`, and live tribunal run.

## 3. Quality gates

| Gate | Command | Requirement |
| --- | --- | --- |
| Unit/integration tests | `uv run pytest -q` | all pass |
| Lint | `uv run ruff check --select E,F,W,S,B .` | zero findings |
| Static security | `semgrep --config p/default --error .` | zero findings |
| Tribunal | live adversarial CLI runs | unanimous pass |

## 4. Post-1.0 roadmap

### 1.1 — Generator and phase depth

- [ ] Matrix/merge generator cardinality analysis where statically decidable.
- [ ] Argo CD `syncOptions` and `Prune=false` protection checks.
- [ ] Flux `deletionPolicy` / `force` blast-radius review.
- [ ] Cross-namespace ownership correlation for Flux `targetNamespace`.

### 1.2 — Policy and integration

- [ ] Baseline suppression file with expiring waivers.
- [ ] GitHub Actions composite action wrapper.
- [ ] Native GitLab Code Quality report format.
- [ ] Optional `--max-findings` and per-rule severity overrides.

### 2.0 — Ecosystem graph

- [ ] HelmRelease `dependsOn` readiness semantics parity.
- [ ] Kustomize overlay path collision detection.
- [ ] Multi-repository graph mode with explicit external reference allowlists.

## 5. Out of scope (by design)

- Talking to a Kubernetes API server or cluster.
- Rendering Helm charts or running Kustomize builds.
- Storing credentials, tokens, or cluster state.
- Local language models or network-based inference.

## 6. Definition of done

A release is done only when tests, lint, static security, and the live adversarial
tribunal all pass, the README contains real captured CLI output, and the package
publishes cleanly from a fresh `uv venv`.
