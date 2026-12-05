"""Tests for the Baysöz Labs GitOps reconciliation oracle (baysozlabs@proton.me)."""

from __future__ import annotations

import json
from pathlib import Path

from baysoz_gitopslattice import __version__
from baysoz_gitopslattice.catalog import RULES
from baysoz_gitopslattice.loader import load_paths
from baysoz_gitopslattice.rules import run_rules
from baysoz_gitopslattice.sarif import to_sarif

FIXTURES = Path(__file__).parent / "fixtures"


def _sarif_document() -> dict:
    resources, files, documents = load_paths([str(FIXTURES / "adversarial.yaml")])
    result = run_rules(resources, files, documents)
    return json.loads(to_sarif(result, __version__))


def test_sarif_envelope_and_attribution() -> None:
    document = _sarif_document()
    assert document["version"] == "2.1.0"
    assert document["$schema"].endswith("sarif-2.1.0.json")
    driver = document["runs"][0]["tool"]["driver"]
    assert driver["name"] == "gitopslattice"
    assert "Baysöz Labs" in driver["organization"]
    assert "baysozlabs@proton.me" in driver["organization"]
    assert driver["version"] == __version__


def test_sarif_contains_every_catalog_rule() -> None:
    document = _sarif_document()
    rules = document["runs"][0]["tool"]["driver"]["rules"]
    assert [rule["id"] for rule in rules] == sorted(RULES)


def test_sarif_results_are_indexed_and_located() -> None:
    document = _sarif_document()
    run = document["runs"][0]
    rule_ids = [rule["id"] for rule in run["tool"]["driver"]["rules"]]
    results = run["results"]
    assert results
    for item in results:
        assert item["ruleId"] in rule_ids
        assert rule_ids[item["ruleIndex"]] == item["ruleId"]
        assert item["level"] in {"error", "warning", "note"}
        location = item["locations"][0]["physicalLocation"]
        assert location["artifactLocation"]["uri"]
        assert location["region"]["startLine"] >= 1


def test_sarif_is_byte_for_byte_deterministic() -> None:
    resources, files, documents = load_paths([str(FIXTURES / "adversarial.yaml")])
    result = run_rules(resources, files, documents)
    first = to_sarif(result, __version__)
    second = to_sarif(result, __version__)
    assert first == second
