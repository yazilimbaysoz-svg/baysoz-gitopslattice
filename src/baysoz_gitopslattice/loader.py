"""Deterministic, offline YAML loading for the GitOps reconciliation oracle.

Maintained by Baysöz Labs <baysozlabs@proton.me>.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from .model import Resource

__all__ = ["LoadError", "iter_yaml_files", "load_paths", "load_text", "parse_documents"]

_SUPPORTED_SUFFIXES = (".yaml", ".yml")


class LoadError(Exception):
    """Raised when an input path cannot be read or is not valid YAML."""


def _string_map(value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    result: dict[str, str] = {}
    for key, item in value.items():
        result[str(key)] = str(item)
    return result


def _line_of(node: yaml.Node | None) -> int | None:
    if node is None:
        return None
    mark = getattr(node, "start_mark", None)
    if mark is None:
        return None
    return int(mark.line) + 1


def iter_yaml_files(paths: list[str]) -> list[Path]:
    """Expand input paths into a sorted list of YAML files.

    Directories are searched recursively while hidden VCS metadata such as
    ``.git`` is ignored. The result is sorted so that scans are reproducible.
    """
    files: list[Path] = []
    for raw in paths:
        candidate = Path(raw)
        if not candidate.exists():
            raise LoadError(f"input path does not exist: {raw}")
        if candidate.is_dir():
            for entry in candidate.rglob("*"):
                if not entry.is_file():
                    continue
                if entry.suffix.lower() not in _SUPPORTED_SUFFIXES:
                    continue
                if ".git" in entry.parts:
                    continue
                files.append(entry)
        elif candidate.is_file():
            files.append(candidate)
        else:
            raise LoadError(f"input path is not a regular file or directory: {raw}")
    return sorted(files, key=lambda item: str(item))


def parse_documents(text: str, source: str) -> tuple[list[Resource], int]:
    """Parse a multi-document YAML stream into normalized resources.

    Only mapping documents that expose both ``apiVersion`` and ``kind`` are
    treated as Kubernetes objects. Every other document is counted but skipped.
    """
    try:
        nodes = list(yaml.compose_all(text))
        documents = list(yaml.safe_load_all(text))
    except yaml.YAMLError as exc:
        raise LoadError(f"{source}: invalid YAML: {exc}") from exc

    resources: list[Resource] = []
    for index, document in enumerate(documents):
        if not isinstance(document, dict):
            continue
        api_version = document.get("apiVersion")
        kind = document.get("kind")
        if not isinstance(api_version, str) or not isinstance(kind, str):
            continue
        metadata = document.get("metadata")
        if not isinstance(metadata, dict):
            metadata = {}
        raw_name = metadata.get("name") or metadata.get("generateName") or ""
        raw_namespace = metadata.get("namespace") or ""
        node = nodes[index] if index < len(nodes) else None
        resources.append(
            Resource(
                path=source,
                doc_index=index,
                api_version=api_version,
                kind=kind,
                name=str(raw_name) if raw_name else "",
                namespace=str(raw_namespace) if raw_namespace else "",
                labels=_string_map(metadata.get("labels")),
                annotations=_string_map(metadata.get("annotations")),
                body=document,
                line=_line_of(node),
            )
        )
    return resources, len(documents)


def load_text(text: str, source: str = "<stdin>") -> tuple[list[Resource], int]:
    """Parse YAML supplied directly (used for stdin and tests)."""
    return parse_documents(text, source)


def load_paths(paths: list[str]) -> tuple[list[Resource], int, int]:
    """Load every YAML document below the supplied paths.

    Returns the parsed resources, the number of files read, and the number of
    raw YAML documents encountered.
    """
    files = iter_yaml_files(paths)
    resources: list[Resource] = []
    document_count = 0
    for file_path in files:
        try:
            text = file_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise LoadError(f"{file_path}: cannot read file: {exc}") from exc
        file_resources, count = parse_documents(text, str(file_path))
        resources.extend(file_resources)
        document_count += count
    return resources, len(files), document_count
