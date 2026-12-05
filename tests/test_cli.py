"""Tests for the Baysöz Labs GitOps reconciliation oracle (baysozlabs@proton.me)."""

from __future__ import annotations

import io
import json
import sys
import textwrap
from pathlib import Path

import pytest

from baysoz_gitopslattice.cli import main

FIXTURES = Path(__file__).parent / "fixtures"
CLEAN = str(FIXTURES / "clean.yaml")
ADVERSARIAL = str(FIXTURES / "adversarial.yaml")


def test_version_attributes_baysoz_labs(capsys) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["--version"])
    assert excinfo.value.code == 0
    output = capsys.readouterr().out
    assert "gitopslattice 1.0.0" in output
    assert "Baysöz Labs" in output
    assert "baysozlabs@proton.me" in output


def test_help_attributes_baysoz_labs(capsys) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["--help"])
    assert excinfo.value.code == 0
    output = capsys.readouterr().out
    assert "Baysöz Labs" in output
    assert "baysozlabs@proton.me" in output
    assert "Offline GitOps reconciliation-graph oracle" in output
    assert "--fail-on" in output


def test_clean_scan_exits_zero(capsys) -> None:
    assert main([CLEAN]) == 0
    output = capsys.readouterr().out
    assert "GitOps Reconciliation Oracle" in output
    assert "Baysöz Labs" in output
    assert "No reconciliation-graph violations detected." in output


def test_adversarial_scan_fails_and_reports_rules(capsys) -> None:
    assert main([ADVERSARIAL]) == 1
    output = capsys.readouterr().out
    for rule_id in ("GITOPS001", "GITOPS003", "GITOPS005", "GITOPS007", "GITOPS008", "GITOPS009"):
        assert rule_id in output
    assert "Gate (fail-on=high): FAIL" in output


def test_fail_on_none_never_fails(capsys) -> None:
    assert main([ADVERSARIAL, "--fail-on", "none"]) == 0
    output = capsys.readouterr().out
    assert "Gate (fail-on=none): PASS" in output


def test_fail_on_threshold_is_respected(tmp_path, capsys) -> None:
    manifest = tmp_path / "app.yaml"
    manifest.write_text(
        textwrap.dedent(
            """
            apiVersion: argoproj.io/v1alpha1
            kind: Application
            metadata:
              name: medium-only
              namespace: argocd
            spec:
              project: default
              syncPolicy:
                automated:
                  prune: true
            """
        ),
        encoding="utf-8",
    )
    assert main([str(manifest), "--fail-on", "high"]) == 0
    assert main([str(manifest), "--fail-on", "medium"]) == 1
    capsys.readouterr()


def test_json_output_is_valid_and_attributed(capsys) -> None:
    assert main([ADVERSARIAL, "--format", "json"]) == 1
    document = json.loads(capsys.readouterr().out)
    assert document["tool"] == "gitopslattice"
    assert document["version"] == "1.0.0"
    assert document["author"] == "Baysöz Labs <baysozlabs@proton.me>"
    assert document["scanned"]["files"] == 1
    assert document["summary"]["total"] == len(document["findings"])
    rule_ids = {finding["rule_id"] for finding in document["findings"]}
    assert "GITOPS001" in rule_ids


def test_sarif_output_is_valid_json(capsys) -> None:
    assert main([ADVERSARIAL, "--format", "sarif"]) == 1
    document = json.loads(capsys.readouterr().out)
    assert document["version"] == "2.1.0"
    driver = document["runs"][0]["tool"]["driver"]
    assert "Baysöz Labs" in driver["organization"]
    assert document["runs"][0]["results"]


def test_stdin_scan(monkeypatch, capsys) -> None:
    manifest = io.StringIO(
        "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: stdin-one\n"
    )
    monkeypatch.setattr(sys, "stdin", manifest)
    assert main(["-", "--format", "json"]) == 0
    document = json.loads(capsys.readouterr().out)
    assert document["scanned"] == {"files": 1, "documents": 1}
    assert document["findings"] == []


def test_missing_path_returns_usage_error(capsys) -> None:
    assert main([str(FIXTURES / "does-not-exist.yaml")]) == 2
    captured = capsys.readouterr()
    assert "gitopslattice: error:" in captured.err
    assert "does not exist" in captured.err


def test_text_output_is_deterministic(capsys) -> None:
    assert main([ADVERSARIAL]) == 1
    first = capsys.readouterr().out
    assert main([ADVERSARIAL]) == 1
    second = capsys.readouterr().out
    assert first == second


def test_no_dangling_suppresses_rule(tmp_path, capsys) -> None:
    manifest = tmp_path / "dangling.yaml"
    manifest.write_text(
        textwrap.dedent(
            """
            apiVersion: kustomize.toolkit.fluxcd.io/v1
            kind: Kustomization
            metadata:
              name: orphan
              namespace: flux-system
            spec:
              dependsOn:
                - name: absent
              interval: 5m
              prune: true
              wait: true
            """
        ),
        encoding="utf-8",
    )
    assert main([str(manifest), "--fail-on", "medium", "--format", "json"]) == 1
    with_dangling = json.loads(capsys.readouterr().out)
    assert any(finding["rule_id"] == "GITOPS002" for finding in with_dangling["findings"])

    assert main(
        [str(manifest), "--fail-on", "medium", "--no-dangling", "--format", "json"]
    ) == 0
    without_dangling = json.loads(capsys.readouterr().out)
    assert all(finding["rule_id"] != "GITOPS002" for finding in without_dangling["findings"])
