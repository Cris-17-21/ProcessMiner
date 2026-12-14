"""ProcessMiner deterministic engine tests."""
import sys
import json
import subprocess
from zoneinfo import ZoneInfo

import pytest
import math
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend.engines.engine import analyze, load_csv, normalize_events
from datasets.generator import generate_rows


def test_known_log_metrics_and_stable_timestamp_tie():
    rows = [
        {"case_id":"a", "activity":"Start", "timestamp":"2026-01-01T00:00:00Z"},
        {"case_id":"a", "activity":"End", "timestamp":"2026-01-01T02:00:00Z"},
        {"case_id":"b", "activity":"Start", "timestamp":"2026-01-02T00:00:00Z"},
        {"case_id":"b", "activity":"Start", "timestamp":"2026-01-02T00:00:00Z"},
    ]
    result = analyze(rows)
    assert result["summary"]["caseCount"] == 2
    assert result["summary"]["meanObservedDurationSeconds"] == 3600
    assert result["summary"]["reworkCaseCount"] == 1
    assert [(e["source"],e["target"],e["frequency"]) for e in result["edges"]] == [("Start","End",1),("Start","Start",1)]


def test_invalid_rows_and_missing_offset_reported():
    events, quality = normalize_events([
        {"case_id":"x", "activity":"A", "timestamp":"2026-03-01T10:00:00"},
        {"case_id":"y", "activity":"B", "timestamp":"31/01/2026"},
        {"case_id":"", "activity":"C", "timestamp":"2026-01-01T00:00:00Z"},
    ], source_timezone=ZoneInfo("America/Lima"))
    assert events[0]["timestamp"] == "2026-03-01T15:00:00Z"
    assert len(events) == 1
    assert quality["invalidRows"] == 2
    assert quality["timezoneMissingOffsetRows"] == 1


def test_synthetic_distribution_metrics_reproducible():
    rows = generate_rows()
    assert rows == generate_rows()
    result = analyze(rows)
    assert result["summary"]["caseCount"] == 1000
    assert result["summary"]["reworkCaseCount"] == 250
    assert math.isclose(result["summary"]["meanObservedDurationSeconds"] / 3600, 13.85, abs_tol=1e-9)
    assert len(result["variants"]) == 3
    assert result["quality"]["validRows"] == len(rows)


def test_naive_timestamp_requires_source_timezone():
    events, quality = normalize_events([
        {"case_id": "x", "activity": "A", "timestamp": "2026-03-01T10:00:00"},
    ])
    assert events == []
    assert "requires a source timezone" in quality["errors"][0]["error"]


def test_csv_missing_mapped_header(tmp_path):
    path = tmp_path / "missing.csv"
    path.write_text("case_id,timestamp\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing mapped columns: activity"):
        load_csv(path)


def test_cli_preserves_invalid_rows_in_json(tmp_path):
    path = tmp_path / "mixed.csv"
    path.write_text(
        "timestamp,case_id,activity\n"
        "2026-01-01T00:00:00Z,A,Start\n"
        "2026-01-01T01:00:00Z,B\n",
        encoding="utf-8",
    )
    cli = Path(__file__).resolve().parents[1] / "analyze_csv.py"
    run = subprocess.run([sys.executable, str(cli), str(path)], capture_output=True,
                         text=True, check=True, cwd=tmp_path, stdin=subprocess.DEVNULL)
    result = json.loads(run.stdout)
    assert result["summary"]["caseCount"] == 1
    assert result["quality"]["inputRows"] == 2
    assert result["quality"]["invalidRows"] == 1
    assert result["quality"]["errors"][0]["row"] == 2
