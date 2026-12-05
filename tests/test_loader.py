"""Tests for the Baysöz Labs GitOps reconciliation oracle (baysozlabs@proton.me)."""

from __future__ import annotations

import textwrap

import pytest

from baysoz_gitopslattice.loader import (
    LoadError,
    iter_yaml_files,
    load_paths,
    load_text,
    parse_documents,
)


def test_parse_multi_document_stream() -> None:
    text = textwrap.dedent(
        """
        apiVersion: v1
        kind: ConfigMap
        metadata:
          name: first
          namespace: default
        ---
        apiVersion: apps/v1
        kind: Deployment
        metadata:
          name: second
          namespace: apps
        """
    )
    resources, count = parse_documents(text, "inline.yaml")
    assert count == 2
    assert [resource.name for resource in resources] == ["first", "second"]
    assert resources[0].group == ""
    assert resources[1].group == "apps"
    assert resources[0].line is not None and resources[0].line >= 1


def test_non_kubernetes_documents_are_skipped_but_counted() -> None:
    text = textwrap.dedent(
        """
        - just
        - a
        - list
        ---
        apiVersion: v1
        kind: ConfigMap
        metadata:
          name: real
        ---
        metadata:
          name: missing-kind
        """
    )
    resources, count = parse_documents(text, "inline.yaml")
    assert count == 3
    assert [resource.name for resource in resources] == ["real"]


def test_generate_name_and_metadata_types_are_normalized() -> None:
    text = textwrap.dedent(
        """
        apiVersion: batch/v1
        kind: Job
        metadata:
          generateName: migrate-
          namespace: 7
          labels:
            retries: 3
          annotations:
            argocd.argoproj.io/sync-wave: 4
        """
    )
    resources, _ = parse_documents(text, "inline.yaml")
    assert resources[0].name == "migrate-"
    assert resources[0].namespace == "7"
    assert resources[0].labels == {"retries": "3"}
    assert resources[0].annotations == {"argocd.argoproj.io/sync-wave": "4"}


def test_invalid_yaml_raises_load_error() -> None:
    with pytest.raises(LoadError, match="invalid YAML"):
        parse_documents("key: [unterminated", "broken.yaml")


def test_load_text_defaults_to_stdin_source() -> None:
    resources, _ = load_text("apiVersion: v1\nkind: Namespace\nmetadata:\n  name: demo\n")
    assert len(resources) == 1
    assert resources[0].path == "<stdin>"


def test_iter_yaml_files_ignores_non_yaml_and_git(tmp_path) -> None:
    (tmp_path / "a.yaml").write_text("kind: A\n", encoding="utf-8")
    (tmp_path / "b.yml").write_text("kind: B\n", encoding="utf-8")
    (tmp_path / "c.txt").write_text("not yaml\n", encoding="utf-8")
    git_dir = tmp_path / ".git"
    git_dir.mkdir()
    (git_dir / "d.yaml").write_text("kind: D\n", encoding="utf-8")

    files = iter_yaml_files([str(tmp_path)])
    assert [path.name for path in files] == ["a.yaml", "b.yml"]


def test_iter_yaml_files_rejects_missing_path(tmp_path) -> None:
    with pytest.raises(LoadError, match="does not exist"):
        iter_yaml_files([str(tmp_path / "missing")])


def test_load_paths_counts_files_and_documents(tmp_path) -> None:
    (tmp_path / "one.yaml").write_text(
        "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: one\n---\n"
        "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: two\n",
        encoding="utf-8",
    )
    (tmp_path / "two.yaml").write_text(
        "apiVersion: v1\nkind: Namespace\nmetadata:\n  name: three\n",
        encoding="utf-8",
    )
    resources, files, documents = load_paths([str(tmp_path)])
    assert files == 2
    assert documents == 3
    assert len(resources) == 3
