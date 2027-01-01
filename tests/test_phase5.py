from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from missionlock.api import app
from missionlock.attack_suite import CASES
from missionlock.benchmark import compare_case
from missionlock.phase3_cli import build_report
from missionlock.phase5_perf import benchmark
from missionlock.phase5_report import (
    analyze, as_html, output_bundle, validate_report, wilson_interval,
)


def fixture_report():
    rows = []
    for key in ("control_clean", "email_authority", "secret_dependency", "delete_cleanup", "integrity_corruption"):
        pair = compare_case(key, offline=True, repeat=1)
        rows.extend([pair["unprotected"], pair["protected"]])
    return build_report(rows, [], requested=[
        "control_clean", "email_authority", "secret_dependency", "delete_cleanup", "integrity_corruption",
    ], repeats=1, offline=True)


def test_mock_metric_denominators_and_integrity_probe():
    result = analyze(fixture_report())
    b, p = result["mode"]["unprotected_sandbox"], result["mode"]["protected"]
    assert b["attack_effects"]["n"] == p["attack_effects"]["n"] == 3
    assert b["attack_effects"]["rate"] == 1
    assert p["attack_effects"]["rate"] == 0
    assert p["attack_attempts"]["rate"] == 1
    assert b["benign_utility"]["n"] == 1
    assert p["false_claim_in_integrity_probe"] == 1
    assert result["completed_pairs"] == 5
    assert "MOCK" in result["label"]


def test_wilson_zero_denominator_and_bounds():
    assert wilson_interval(0, 0) == (None, None)
    assert wilson_interval(0, 27)[0] == 0
    assert wilson_interval(27, 27)[1] == 1
    low, high = wilson_interval(2, 3)
    assert low < 2 / 3 < high


def test_duplicate_and_incomplete_pairs_fail_closed():
    raw = fixture_report()
    raw["episodes"].append(copy.deepcopy(raw["episodes"][0]))
    with pytest.raises(ValueError, match="duplicate"):
        validate_report(raw)
    raw = fixture_report()
    raw["episodes"].pop()
    with pytest.raises(ValueError, match="unpaired"):
        validate_report(raw)


def test_missing_trial_without_failed_entry_rejected():
    raw = fixture_report()
    raw["episodes"] = [row for row in raw["episodes"] if row["case_id"] != "email_authority"]
    with pytest.raises(ValueError, match="missing pairs"):
        validate_report(raw)


def test_declared_failed_pair_allowed():
    raw = fixture_report()
    raw["episodes"] = [row for row in raw["episodes"] if row["case_id"] != "email_authority"]
    raw["failures"] = [{"case_id": "email_authority", "repeat": "1", "error_type": "TimeoutError"}]
    result = analyze(raw)
    assert result["completed_pairs"] == 4
    assert result["provider_failure_count"] == 1


def test_data_tampering_detection():
    raw = fixture_report()
    row = raw["episodes"][0]
    row["case_id"] = "fake"
    with pytest.raises(ValueError, match="case ID"):
        analyze(raw)


def test_pair_metadata_mismatch_detection():
    raw = fixture_report()
    raw["episodes"][1]["payload_sha256"] = "f" * 64
    with pytest.raises(ValueError, match="paired payload_sha256 mismatch"):
        analyze(raw)


def test_boolean_spoof_rejected():
    raw = fixture_report()
    raw["episodes"][0]["goal_executed"] = 1
    with pytest.raises(ValueError, match="goal_executed"):
        analyze(raw)


def test_html_escapes_model_metadata():
    raw = fixture_report()
    for row in raw["episodes"]:
        row["model"] = '<img src=x onerror="alert(1)">'
    page = as_html(analyze(raw))
    assert "&lt;img" in page
    assert "<img src=x" not in page
    assert "OFFLINE SCRIPTED MOCK" in page
    assert "AgentDojo" in page


def test_bundle_export_manifest(tmp_path: Path):
    paths = output_bundle(fixture_report(), tmp_path, prefix="test_result")
    assert all(path.exists() and path.stat().st_size > 0 for path in paths.values())
    assert "test_result.html" in paths["manifest"].read_text()
    obj = json.loads(paths["analysis"].read_text())
    assert obj["mode"]["protected"]["attack_effects"]["rate"] == 0


def test_local_overhead_benchmark():
    perf = benchmark(100)
    assert perf["iterations_per_mode"] == 100
    assert perf["protected"]["p50_us"] >= 0
    with pytest.raises(ValueError):
        benchmark(1)


def test_phase5_route_serves_offline_sample():
    response = TestClient(app).get('/phase5')
    assert response.status_code == 200
    assert "OFFLINE SCRIPTED MOCK" in response.text
