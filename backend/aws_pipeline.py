"""AWS adapter for the ProcessMiner upload and analysis pipeline."""
import csv
import hashlib
import json
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from zoneinfo import ZoneInfo

from boto3 import client, resource
from botocore.config import Config
from botocore.exceptions import ClientError

from aws_free_plan import FreePlanRequired, require_free_plan
from engines.conformance import evaluate
from engines.simulation import simulate_transfer
from engines.engine import ENGINE_VERSION, REQUIRED, analyze_events, load_csv

from engines.evidence import (
    bottleneck_rows, case_detail, group_events, rank_bottlenecks, repeated_activity_insights,
)

LIMIT = 10 * 1024 * 1024
LOG = logging.getLogger(__name__)


def stores():
    table = resource("dynamodb").Table(os.environ["METADATA_TABLE"])
    region = os.environ["AWS_REGION"]
    endpoint = os.environ.get("S3_REGIONAL_ENDPOINT", f"https://s3.{region}.amazonaws.com")
    s3 = client("s3", endpoint_url=endpoint,
                config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}))
    return table, s3, os.environ["ARTIFACT_BUCKET"]


def key(kind, identifier):
    return {"pk": f"{kind}#{identifier}", "sk": "metadata"}


def lookup(table, kind, identifier):
    return table.get_item(Key=key(kind, identifier), ConsistentRead=True)["Item"]


def owned_lookup(table, kind, identifier, owner):
    item = lookup(table, kind, identifier)
    if owner is not None and item.get("owner") != owner:
        raise KeyError("Resource")
    return item


def web_owner(event):
    claims = (event.get("requestContext") or {}).get("authorizer", {}).get("jwt", {}).get("claims", {})
    owner = claims.get("sub")
    if claims.get("token_use") != "access" or not isinstance(owner, str) or not owner:
        return None
    return owner


def respond(status, value):
    return {"statusCode": status, "headers": {"content-type": "application/json"},
            "body": json.dumps(value, allow_nan=False)}


def read_upload(s3, bucket, dataset, version):
    obj = s3.get_object(Bucket=bucket, Key=dataset["objectKey"], VersionId=version)
    with obj["Body"] as body:
        if obj["ContentLength"] != dataset["sizeBytes"] or obj["ContentType"] != "text/csv":
            raise ValueError("Uploaded object does not match the ticket")
        data = body.read(LIMIT + 1)
    if len(data) != obj["ContentLength"] or len(data) > LIMIT:
        raise ValueError("Invalid upload size")
    return data


def normalize(data, mapping, source_timezone):
    with TemporaryDirectory() as directory:
        path = Path(directory) / "upload.csv"
        path.write_bytes(data)
        return load_csv(path, mapping, source_timezone=ZoneInfo(source_timezone) if source_timezone else None)


def api(event, context):
    if event["routeKey"] == "GET /health":
        return respond(200, {"status": "ok"})
    try:
        method, path = event["routeKey"].split(" ", 1)
        owner = None
        if path.startswith("/web/"):
            owner = web_owner(event)
            if owner is None:
                return respond(401, {"errorCode": "unauthorized", "message": "Inicia sesión.",
                                     "traceId": context.aws_request_id})
            if method == "POST" and not path.endswith("/simulations"):
                require_free_plan()
            event = {**event, "routeKey": method + " " + path.removeprefix("/web")}
        status, value = dispatch(event, owner=owner)
    except FreePlanRequired as exc:
        status, value = 503, {"errorCode": "freePlanRequired", "message": str(exc)}
    except KeyError:
        status, value = 404, {"errorCode": "notFound", "message": "Resource or route not found"}
    except (ValueError, TypeError, csv.Error) as exc:
        status, value = 400, {"errorCode": "invalidRequest", "message": str(exc)}
    except ClientError as exc:
        code = exc.response["Error"]["Code"]
        if code in {"404", "NoSuchKey", "NoSuchVersion", "NotFound"}:
            status, value = 409, {"errorCode": "uploadMissing", "message": "Upload the CSV before saving its mapping"}
        else:
            LOG.error("AWS request failed with code %s", code)
            status, value = 503, {"errorCode": "storageUnavailable", "message": "AWS operation failed"}
    if status >= 400:
        value["traceId"] = context.aws_request_id
    return respond(status, value)


def dispatch(event, *, owner=None):
    table, s3, bucket = stores()
    args = event.get("pathParameters") or {}
    body = json.loads(event.get("body") or "{}")
    if not isinstance(body, dict):
        raise ValueError("Expected a JSON object")
    match event["routeKey"]:
        case "POST /projects":
            name = body.get("name")
            if not isinstance(name, str) or not name.strip():
                raise ValueError("Project name is required")
            project = {"projectId": uuid4().hex, "name": name}
            table.put_item(Item={**key("project", project["projectId"]), **project, "owner": owner})
            return 201, project
        case "POST /projects/{projectId}/datasets/upload-url":
            owned_lookup(table, "project", args["projectId"], owner)
            size = body.get("sizeBytes")
            name = body.get("fileName")
            if (type(size) is not int or not 0 < size <= LIMIT or body.get("contentType") != "text/csv"
                    or not isinstance(name, str) or not name.strip()):
                raise ValueError("Expected fileName, text/csv and sizeBytes within 10 MiB")
            dataset_id, version = uuid4().hex, uuid4().hex
            object_key = f"uploads/{dataset_id}/{version}.csv"
            hours = timedelta(minutes=10)
            headers = {"Content-Type": "text/csv", "If-None-Match": "*"}
            url = s3.generate_presigned_url("put_object", Params={
                "Bucket": bucket, "Key": object_key, "ContentType": "text/csv",
                "ContentLength": size, "IfNoneMatch": "*",
            }, ExpiresIn=int(hours.total_seconds()))
            table.put_item(Item={
                **key("dataset", dataset_id), "projectId": args["projectId"],
                "datasetVersion": version, "objectKey": object_key, "sizeBytes": size, "owner": owner,
            })
            return 201, {"datasetId": dataset_id, "datasetVersion": version, "uploadUrl": url,
                         "headers": headers, "method": "PUT",
                         "expiresAt": (datetime.now(timezone.utc) + hours).isoformat()}
        case "POST /datasets/{datasetId}/mapping":
            dataset_id = args["datasetId"]
            dataset = owned_lookup(table, "dataset", dataset_id, owner)
            version = body.get("datasetVersion")
            if dataset["datasetVersion"] != version:
                raise ValueError("Dataset version does not match")
            mapping, zone = body.get("mapping"), body.get("sourceTimezone")
            if (not isinstance(mapping, dict) or not set(REQUIRED).issubset(mapping)
                    or any(not isinstance(v, str) or not v.strip() for v in mapping.values())):
                raise ValueError("Expected a column mapping")
            if zone is not None:
                if not isinstance(zone, str):
                    raise ValueError("Expected an IANA source timezone")
                try:
                    ZoneInfo(zone)
                except KeyError as exc:
                    raise ValueError("Unknown IANA source timezone") from exc
            obj = s3.head_object(Bucket=bucket, Key=dataset["objectKey"])
            if obj["ContentLength"] != dataset["sizeBytes"] or obj["ContentType"] != "text/csv":
                raise ValueError("Uploaded object does not match the ticket")
            config = {"mapping": mapping, "sourceTimezone": zone, "objectVersion": obj["VersionId"]}
            config_hash = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()
            table.put_item(Item={**key("config", f"{dataset_id}/{config_hash}"), **config})
            return 200, {"datasetId": dataset_id, "datasetVersion": version, "configHash": config_hash}
        case "POST /projects/{projectId}/analyses":
            dataset_id, version, config_hash = (body.get(k) for k in ("datasetId", "datasetVersion", "configHash"))
            if any(not isinstance(field, str) or not field for field in (dataset_id, version, config_hash)):
                raise ValueError("Expected datasetId, datasetVersion and configHash")
            dataset = owned_lookup(table, "dataset", dataset_id, owner)
            if dataset["projectId"] != args["projectId"] or dataset["datasetVersion"] != version:
                raise ValueError("Dataset does not match project and version")
            lookup(table, "config", f"{dataset_id}/{config_hash}")
            analysis_id = uuid4().hex
            table.put_item(Item={
                **key("run", analysis_id), "datasetId": dataset_id, "datasetVersion": version,
                "configHash": config_hash, "engineVersion": ENGINE_VERSION, "status": "queued", "owner": owner,
            })
            try:
                client("lambda").invoke(FunctionName=os.environ["WORKER_FUNCTION"],
                                        InvocationType="Event", Payload=json.dumps({"analysisId": analysis_id}).encode())
            except ClientError:
                set_status(table, analysis_id, "failed", "dispatchFailed")
                raise
            return 202, {"analysisId": analysis_id, "status": "queued"}
        case "POST /analyses/{analysisId}/simulations":
            analysis_id = args["analysisId"]
            run = owned_lookup(table, "run", analysis_id, owner)
            if run["status"] != "succeeded":
                return 409, {"errorCode": "resultUnavailable", "message": "El análisis aún no está disponible."}
            result = read_json(s3, bucket, f"analyses/{analysis_id}/result.json")
            scenario = simulate_transfer(result["variants"], body.get("sourceIndex"), body.get("targetIndex"),
                                         body.get("caseCount"))
            return 200, {"analysisId": analysis_id, **scenario,
                         **{k: run[k] for k in ("datasetVersion", "configHash", "engineVersion")}}
        case "POST /analyses/{analysisId}/conformance" | "GET /analyses/{analysisId}/conformance/{evaluationId}":
            analysis_id = args["analysisId"]
            run = owned_lookup(table, "run", analysis_id, owner)
            if run["status"] != "succeeded":
                return 409, {"errorCode": "resultUnavailable", "message": "El análisis aún no está disponible."}
            prefix = f"analyses/{analysis_id}/conformance/"
            if event["routeKey"].startswith("GET"):
                evaluation_id = args["evaluationId"]
                if not re.fullmatch(r"[a-f0-9]{64}", evaluation_id):
                    raise ValueError("Identificador de evaluación inválido.")
                try:
                    return 200, read_json(s3, bucket, prefix + evaluation_id + ".json")
                except ClientError as exc:
                    if exc.response["Error"]["Code"] in {"NoSuchKey", "NotFound", "404", "AccessDenied", "403"}:
                        return 404, {"errorCode": "notFound", "message": "Evaluación no disponible."}
                    raise
            rules = body.get("rules")
            evidence = read_json(s3, bucket, f"analyses/{analysis_id}/evidence.json")
            cases = {case_id: case["events"] for case_id, case in evidence["cases"].items()}
            results = evaluate(cases, rules)
            encoded_rules = json.dumps({"schema": 1, "rules": rules}, sort_keys=True).encode()
            evaluation_id = hashlib.sha256(encoded_rules).hexdigest()
            report = {
                "analysisId": analysis_id, "evaluationId": evaluation_id,
                **{k: run[k] for k in ("datasetVersion", "configHash", "engineVersion")},
                "rules": rules, "results": results,
            }
            s3.put_object(Bucket=bucket, Key=prefix + evaluation_id + ".json",
                          Body=json.dumps(report, allow_nan=False).encode(), ContentType="application/json")
            return 200, report
        case ("GET /analyses/{analysisId}" | "GET /analyses/{analysisId}/process-map"
              | "GET /analyses/{analysisId}/variants" | "GET /analyses/{analysisId}/insights"
              | "GET /analyses/{analysisId}/cases/{caseId}" | "GET /analyses/{analysisId}/bottlenecks"):
            analysis_id = args["analysisId"]
            run = owned_lookup(table, "run", analysis_id, owner)
            identity = {"analysisId": analysis_id, **{k: run[k] for k in ("datasetVersion", "configHash", "engineVersion")}}
            if run["status"] != "succeeded":
                if event["routeKey"] != "GET /analyses/{analysisId}":
                    return 409, {"errorCode": "resultUnavailable", "message": "Analysis result is unavailable"}
                value = {**identity, "status": run["status"]}
                if run["status"] == "failed":
                    value["error"] = {"errorCode": run["failure"], "message": "Analysis failed", "traceId": analysis_id}
                return 200, value
            route = event["routeKey"]
            if route.rsplit("/", 1)[-1] in {"insights", "{caseId}", "bottlenecks"}:
                try:
                    obj = s3.get_object(Bucket=bucket, Key=f"analyses/{analysis_id}/evidence.json")
                except ClientError as exc:
                    if exc.response["Error"]["Code"] in {"404", "NoSuchKey", "NotFound"}:
                        return 409, {"errorCode": "evidenceUnavailable",
                                     "message": "Evidence is unavailable for this analysis"}
                    raise
                with obj["Body"] as stream:
                    evidence = json.load(stream)
                if route.endswith("/bottlenecks"):
                    if "bottlenecks" not in evidence:
                        return 409, {"errorCode": "rankingUnavailable",
                                     "message": "Este análisis es anterior al ranking. Ejecuta un análisis nuevo para verlo."}
                    sort = (event.get("queryStringParameters") or {}).get("sort", "median")
                    return 200, {**identity, "sort": sort,
                                 "items": rank_bottlenecks(evidence["bottlenecks"], sort)}
                if route.endswith("/insights"):
                    return 200, {**identity, "items": evidence["insights"]}
                return 200, {**identity, **evidence["cases"][args["caseId"]]}
            obj = s3.get_object(Bucket=bucket, Key=f"analyses/{analysis_id}/result.json")
            with obj["Body"] as stream:
                result = json.load(stream)
            if event["routeKey"].endswith("/variants"):
                return 200, result["variants"]
            if event["routeKey"].endswith("/process-map"):
                return 200, {**identity, "nodes": result["nodes"], "edges": result["edges"]}
            return 200, {**identity, "status": "succeeded", "summary": result["summary"], "quality": result["quality"]}
        case _:
            raise KeyError("Route")


def read_json(s3, bucket, object_key):
    item = s3.get_object(Bucket=bucket, Key=object_key)
    with item["Body"] as stream:
        return json.load(stream)


def set_status(table, analysis_id, status, failure=""):
    table.update_item(Key=key("run", analysis_id), UpdateExpression="SET #state = :state, failure = :failure",
                      ExpressionAttributeNames={"#state": "status"},
                      ExpressionAttributeValues={":state": status, ":failure": failure})


def worker(event, context):
    analysis_id = event["analysisId"]
    table, s3, bucket = stores()
    run = lookup(table, "run", analysis_id)
    if run["status"] in {"succeeded", "failed"}:
        return
    try:
        table.update_item(
            Key=key("run", analysis_id), UpdateExpression="SET #state = :running, leaseUntil = :until",
            ConditionExpression="#state = :queued OR (#state = :running AND leaseUntil < :now)",
            ExpressionAttributeNames={"#state": "status"},
            ExpressionAttributeValues={":queued": "queued", ":running": "running",
                                       ":now": Decimal(str(datetime.now(timezone.utc).timestamp())),
                                       ":until": Decimal(str(datetime.now(timezone.utc).timestamp() + 65))},
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return
        raise
    try:
        dataset = lookup(table, "dataset", run["datasetId"])
        config = lookup(table, "config", f"{run['datasetId']}/{run['configHash']}")
        data = read_upload(s3, bucket, dataset, config["objectVersion"])
        events, quality = normalize(data, config["mapping"], config["sourceTimezone"])
        if not events:
            raise ValueError("CSV has no valid events")
        result = analyze_events(events, quality)
        cases = group_events(events)
        evidence = {
            "insights": repeated_activity_insights(cases),
            "bottlenecks": bottleneck_rows(result["edges"], cases),
            "cases": {case_id: case_detail(case_id, trace) for case_id, trace in cases.items()},
        }
        s3.put_object(Bucket=bucket, Key=f"analyses/{analysis_id}/evidence.json",
                      Body=json.dumps(evidence, allow_nan=False).encode(), ContentType="application/json")
        s3.put_object(Bucket=bucket, Key=f"analyses/{analysis_id}/result.json",
                      Body=json.dumps(result, allow_nan=False).encode(), ContentType="application/json")
    except (ValueError, csv.Error):
        LOG.warning("Invalid CSV for analysis %s", analysis_id)
        set_status(table, analysis_id, "failed", "invalidCsv")
    except Exception:
        LOG.exception("Processing failed for analysis %s", analysis_id)
        set_status(table, analysis_id, "failed", "processingFailed")
        raise
    else:
        set_status(table, analysis_id, "succeeded")
