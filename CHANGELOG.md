# Changelog

All notable changes to `baysoz-gitopslattice` are documented here. The format is
based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Maintained by **Baysöz Labs** (`baysozlabs@proton.me`).

## [1.0.0] — 2026-12-05

### Added

- Offline multi-document YAML loader with per-document line attribution.
- Flux `dependsOn` reconciliation graph with deterministic cycle detection
  (GITOPS001) and dangling-target detection (GITOPS002).
- Readiness-gating analysis for Flux `wait` and `healthChecks` (GITOPS003,
  GITOPS004).
- Cross-controller dual-ownership detection across Argo CD and Flux labels
  (GITOPS005).
- Argo CD automated-sync self-heal analysis (GITOPS006).
- Argo CD CRD/custom-resource phase-and-wave ordering analysis (GITOPS007).
- ApplicationSet list-generator name-collision detection (GITOPS008).
- Duplicate Argo CD Application identity detection (GITOPS009).
- Deterministic text, JSON, and SARIF 2.1.0 reports.
- CLI with `--format`, `--fail-on`, `--no-dangling`, `--version`, and stdin
  support.
- Enterprise documentation, MIT license, CI workflow, and full test suite.

### Security

- Offline by construction: no network, no cluster access, no dynamic execution.
- Uses `yaml.safe_load_all` and explicit UTF-8 reads.

[1.0.0]: https://github.com/yazilimbaysoz-svg/baysoz-gitopslattice/releases/tag/v1.0.0
