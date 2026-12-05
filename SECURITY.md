# Security Policy — baysoz-gitopslattice

Maintained by **Baysöz Labs** (`baysozlabs@proton.me`).

## Supported versions

| Version | Supported |
| --- | --- |
| 1.x | Yes |
| < 1.0 | No |

## Reporting a vulnerability

Report security issues privately to **baysozlabs@proton.me**. Include:

- affected version,
- a minimal reproducer manifest or command,
- observed behaviour and expected behaviour,
- impact assessment.

Please do **not** open a public issue for an unfixed vulnerability. We aim to
acknowledge reports within 5 business days and to publish a coordinated fix and
advisory where warranted.

## Security model

`baysoz-gitopslattice` is an offline static analyser:

- It never opens network connections, shells out, or imports dynamic modules.
- It never contacts a Kubernetes API server and stores no credentials.
- It reads only the YAML files or stdin explicitly supplied by the operator.
- It uses `yaml.safe_load_all`; arbitrary constructors are not instantiated.
- It writes only to stdout/stderr and never mutates the scanned repository.
- It prints finding metadata, never full document bodies, so secrets embedded in
  YAML are not echoed into CI logs.

## Threat model and non-goals

| Threat | In scope? | Notes |
| --- | --- | --- |
| Malicious YAML causing code execution | Yes | Mitigated by `safe_load_all` |
| Path traversal outside supplied roots | Partial | Only caller-supplied paths are read; `.git` is skipped |
| Denial of service via pathological YAML | Partial | Parsing is bounded by input size; run with CI timeouts |
| Secret exfiltration | Yes | No network egress; document bodies are not printed |
| Cluster compromise | No | The tool never talks to a cluster |
| Supply-chain compromise of PyYAML | Yes | Pinned range; monitor advisories |

## Hardening recommendations

- Run the CLI in a throw-away CI job with read-only repository permissions.
- Keep `PyYAML` updated within the pinned major range.
- Treat `--fail-on high` as the default gate; lower it deliberately.
- Review `--no-dangling` usage in multi-repo environments.

## Static analysis

Every release must pass:

```sh
uv run ruff check --select E,F,W,S,B .
semgrep --config p/default --error .
```
