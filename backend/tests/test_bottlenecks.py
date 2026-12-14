"""Rank elapsed transitions and trace their contributions back to cases."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.local_workspace import LocalWorkspace


def analyze_csv(content):
    workspace = LocalWorkspace()
    project = workspace.create_project("Ranking demo")["projectId"]
    ticket = workspace.upload_csv(project, content)
    configuration = workspace.save_mapping(
        ticket["datasetId"], ticket["datasetVersion"],
        {key: key for key in ("case_id", "activity", "timestamp")},
    )
    return workspace, workspace.start_analysis(project, **configuration)["analysisId"]


@pytest.mark.parametrize(("name", "expected_median", "expected_total"), [
    ("demo_purchases.csv", ("Validación", "Observación"), ("Aprobación", "Compra")),
    ("demo_support.csv", ("Escalamiento", "Resolución"), ("Asignación", "Resolución")),
])
def test_synthetic_rankings_and_evidence(name, expected_median, expected_total):
    workspace, analysis_id = analyze_csv((ROOT / "datasets" / name).read_bytes())
    for mode, expected in [("median", expected_median), ("total", expected_total)]:
        ranking = workspace.get_bottlenecks(analysis_id, mode)
        assert ranking["analysisId"] == analysis_id
        metric = {"median": "medianIntervalSeconds", "total": "totalIntervalSeconds"}[mode]
        assert [edge[metric] for edge in ranking["items"]] == sorted(
            (edge[metric] for edge in ranking["items"]), reverse=True,
        )
        first = ranking["items"][0]
        assert (first["source"], first["target"]) == expected
        assert first["frequency"] == sum(case["occurrences"] for case in first["cases"])
        assert first["caseCount"] == len(first["cases"])
        assert first["totalIntervalSeconds"] == pytest.approx(
            sum(case["totalIntervalSeconds"] for case in first["cases"])
        )
        trace = workspace.get_case(analysis_id, first["cases"][0]["caseId"])
        assert expected in set(zip(
            (event["activity"] for event in trace["events"]),
            (event["activity"] for event in trace["events"][1:]),
        ))
        if name == "demo_support.csv":
            if mode == "median":
                assert first["medianIntervalSeconds"] == 9 * 3600
            else:
                assert first["totalIntervalSeconds"] == 240 * 3600


def test_repeated_transition_has_one_case_with_multiple_occurrences():
    workspace, analysis_id = analyze_csv(
        b"case_id,activity,timestamp\n"
        b"A,X,2026-01-01T00:00:00Z\nA,Y,2026-01-01T01:00:00Z\n"
        b"A,X,2026-01-01T02:00:00Z\nA,Y,2026-01-01T05:00:00Z\n"
    )
    edge = workspace.get_bottlenecks(analysis_id, "median")["items"][0]
    assert edge["medianIntervalSeconds"] == 7200
    assert edge["cases"] == [{"caseId": "A", "occurrences": 2, "totalIntervalSeconds": 14400}]
