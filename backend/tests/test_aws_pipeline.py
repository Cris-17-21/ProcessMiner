"""Exercise the Lambda flow with in-memory AWS responses."""
import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

pytest.importorskip("boto3")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aws_pipeline as pipeline


def test_aws_upload_to_result(monkeypatch):
    items = {}
    objects = {}
    table, s3, invoker = Mock(), Mock(), Mock()

    def put_item(Item):
        items[Item["pk"]] = dict(Item)

    def update_item(Key, ExpressionAttributeValues, **kwargs):
        item = items[Key["pk"]]
        values = ExpressionAttributeValues
        item["status"] = values[":running"] if ":running" in values else values[":state"]
        if ":failure" in values:
            item["failure"] = values[":failure"]

    table.put_item.side_effect = put_item
    table.get_item.side_effect = lambda Key, **kw: (
        {"Item": items[Key["pk"]]} if Key["pk"] in items else {}
    )
    table.update_item.side_effect = update_item
    s3.generate_presigned_url.return_value = "https://example.test/signed"
    csv_data = (
        b"case_id,activity,timestamp\n"
        b"A,Start,2026-01-01T00:00:00Z\n"
        b"A,Start,2026-01-01T00:00:00Z\n"
        b"A,End,2026-01-01T01:00:00Z\n"
    )
    s3.head_object.return_value = {
        "ContentLength": len(csv_data), "ContentType": "text/csv", "VersionId": "s3-v1",
    }
    s3.put_object.side_effect = lambda Key, Body, **kw: objects.update({Key: Body})

    def get_object(Key, **kw):
        if Key.startswith("uploads/"):
            assert kw["VersionId"] == "s3-v1"
            return {**s3.head_object.return_value, "Body": io.BytesIO(csv_data)}
        return {"Body": io.BytesIO(objects[Key])}

    s3.get_object.side_effect = get_object
    monkeypatch.setattr(pipeline, "stores", lambda: (table, s3, "artifacts"))
    monkeypatch.setattr(pipeline, "client", lambda service: invoker)
    monkeypatch.setenv("WORKER_FUNCTION", "worker")

    def call(route, expected, payload=None, query=None, **params):
        reply = pipeline.api({"routeKey": route, "pathParameters": params,
                              "body": json.dumps(payload or {}), "queryStringParameters": query},
                             SimpleNamespace(aws_request_id="request-1"))
        assert reply["statusCode"] == expected, reply
        return json.loads(reply["body"])

    project = call("POST /projects", 201, {"name": "Demo"})["projectId"]
    ticket = call("POST /projects/{projectId}/datasets/upload-url", 201,
                  {"fileName": "demo.csv", "sizeBytes": len(csv_data), "contentType": "text/csv"},
                  projectId=project)
    assert ticket["headers"]["If-None-Match"] == "*"
    config = call("POST /datasets/{datasetId}/mapping", 200,
                  {"datasetVersion": ticket["datasetVersion"],
                   "mapping": {column: column for column in pipeline.REQUIRED}},
                  datasetId=ticket["datasetId"])
    call("POST /projects/{projectId}/analyses", 400, config, projectId="other")
    analysis_id = call("POST /projects/{projectId}/analyses", 202, config,
                       projectId=project)["analysisId"]
    status_route = "GET /analyses/{analysisId}"
    assert call(status_route, 200, analysisId=analysis_id)["status"] == "queued"
    assert invoker.invoke.call_args.kwargs["InvocationType"] == "Event"
    event = json.loads(invoker.invoke.call_args.kwargs["Payload"])
    assert event == {"analysisId": analysis_id}
    pipeline.worker(event, None)
    pipeline.worker(event, None)
    assert s3.put_object.call_count == 2
    assert set(objects) == {f"analyses/{analysis_id}/{name}.json" for name in ("result", "evidence")}
    result = call(status_route, 200, analysisId=analysis_id)
    assert result["status"] == "succeeded"
    assert result["summary"]["meanObservedDurationSeconds"] == 3600
    graph = call("GET /analyses/{analysisId}/process-map", 200, analysisId=analysis_id)
    assert all(edge["frequency"] == 1 for edge in graph["edges"])
    insights = call("GET /analyses/{analysisId}/insights", 200, analysisId=analysis_id)
    insight = insights["items"][0]
    assert (insight["value"], insight["denominator"], insight["caseIds"]) == (1, 1, ["A"])
    case_route = "GET /analyses/{analysisId}/cases/{caseId}"
    case = call(case_route, 200, analysisId=analysis_id, caseId=insight["caseIds"][0])
    assert case["configHash"] == insights["configHash"] == config["configHash"]
    assert case["observedDurationSeconds"] == 3600
    assert [event["sourceOrder"] for event in case["events"]] == [1, 2, 3]
    call(case_route, 404, analysisId=analysis_id, caseId="unknown")

    bottleneck_route = "GET /analyses/{analysisId}/bottlenecks"
    ranking = call(bottleneck_route, 200, query={"sort": "total"}, analysisId=analysis_id)
    assert ranking["sort"] == "total"
    first = ranking["items"][0]
    assert (first["source"], first["target"], first["totalIntervalSeconds"]) == ("Start", "End", 3600)
    assert first["cases"] == [{"caseId": "A", "occurrences": 1, "totalIntervalSeconds": 3600}]
    call(bottleneck_route, 400, query={"sort": "invalid"}, analysisId=analysis_id)

    conformance_route = "POST /analyses/{analysisId}/conformance"
    report = call(conformance_route, 200, {"rules": [
        {"type": "required", "activity": "Approval"},
        {"type": "precedes", "before": "End", "activity": "Start"},
    ]}, analysisId=analysis_id)
    assert report["results"][0]["violations"][0]["reason"] == "missingActivity"
    event = report["results"][1]["violations"][0]
    assert event["sourceOrder"] == 1
    assert report == call("GET /analyses/{analysisId}/conformance/{evaluationId}", 200,
                          analysisId=analysis_id, evaluationId=report["evaluationId"])


def test_web_owners_cannot_read_each_others_analyses(monkeypatch):
    table, s3 = Mock(), Mock()
    table.get_item.return_value = {"Item": {"owner": "first-user", "status": "succeeded"}}
    monkeypatch.setattr(pipeline, "stores", lambda: (table, s3, "artifacts"))

    def read(subject, token_use):
        return pipeline.api({
            "routeKey": "GET /web/analyses/{analysisId}",
            "pathParameters": {"analysisId": "owned-by-first"},
            "requestContext": {"authorizer": {"jwt": {"claims": {
                "sub": subject, "token_use": token_use,
            }}}},
        }, SimpleNamespace(aws_request_id="test"))

    assert read("second-user", "access")["statusCode"] == 404
    assert read("first-user", "id")["statusCode"] == 401
    s3.get_object.assert_not_called()
