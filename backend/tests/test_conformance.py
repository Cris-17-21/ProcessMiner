"""Conformance rules against both demos and a deliberately altered ticket."""
import csv
import io

import pytest

from test_bottlenecks import ROOT, analyze_csv


def test_required_validation_identifies_50_purchase_cases():
    workspace, analysis_id = analyze_csv((ROOT / "datasets/demo_purchases.csv").read_bytes())
    report = workspace.evaluate_conformance(analysis_id, [{"type": "required", "activity": "Validación"}])
    result = report["results"][0]
    assert (result["passed"], result["failed"], result["notApplicable"]) == (950, 50, 0)
    assert result["applicableCases"] == result["totalCases"] == 1000
    first = result["violations"][0]
    assert first == {"caseId": "PUR-0951", "activity": "Validación", "reason": "missingActivity"}
    trace = workspace.get_case(analysis_id, first["caseId"])
    assert all(event["activity"] != "Validación" for event in trace["events"])


@pytest.mark.parametrize("altered", [False, True])
def test_support_precedence_and_not_applicable(altered):
    source = (ROOT / "datasets/demo_support.csv").read_text(encoding="utf-8")
    rows = list(csv.DictReader(io.StringIO(source)))
    if altered:
        first = [row for row in rows if row["case_id"] == "SUP-0001"]
        assigned, resolved = first[1:3]
        assigned["timestamp"], resolved["timestamp"] = resolved["timestamp"], assigned["timestamp"]
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=["case_id", "activity", "timestamp"])
    writer.writeheader()
    writer.writerows(rows)
    workspace, analysis_id = analyze_csv(output.getvalue().encode())
    precedence, optional = workspace.evaluate_conformance(analysis_id, [
        {"type": "precedes", "before": "Asignación", "activity": "Resolución"},
        {"type": "precedes", "before": "Asignación", "activity": "Escalamiento"},
    ])["results"]
    assert (precedence["passed"], precedence["failed"], precedence["notApplicable"]) == (
        (79, 1, 0) if altered else (80, 0, 0)
    )
    assert (optional["passed"], optional["failed"], optional["notApplicable"]) == (20, 0, 60)
    assert optional["applicableCases"] == 20
    if altered:
        violation = precedence["violations"][0]
        assert violation["caseId"] == "SUP-0001"
        trace = workspace.get_case(analysis_id, violation["caseId"])
        event = next(event for event in trace["events"] if event["sourceOrder"] == violation["sourceOrder"])
        assert event["activity"] == "Resolución"
        assert event["timestamp"] == violation["timestamp"]


def test_rejects_precedence_on_same_activity():
    workspace, analysis_id = analyze_csv((ROOT / "datasets/demo_support.csv").read_bytes())
    with pytest.raises(ValueError, match="dos actividades distintas"):
        workspace.evaluate_conformance(analysis_id, [
            {"type": "precedes", "before": "Asignación", "activity": "Asignación"},
        ])
from backend.copilot import answer

def test_copilot_conformance_cites_saved_evaluation_and_case():
    def read(path):
        if path.endswith("/conformance/evaluation"):
            return {"rules": [{"type": "required", "activity": "Validación"}],
                    "results": [{"failed": 50, "applicableCases": 1000,
                                 "violations": [{"caseId": "PUR-0951"}]}]}
        return {"status": "succeeded", "summary": {}}

    def invoke(payload):
        return {"output": {"message": {"content": [
            {"toolUse": {"name": "get_conformance", "input": {"ruleIndex": 0}}},
        ]}}}
    reply = answer("¿Qué casos incumplen?", "analysis", invoke, read, evaluation_id="evaluation")
    assert reply["evaluationId"] == "evaluation"
    assert "50 de 1000" in reply["answer"]
    assert any(item.get("caseId") == "PUR-0951" for item in reply["evidence"])
