"""JWT-authenticated cloud copilot using read-only analysis tools."""
import json
import logging
import os
import re
from datetime import datetime, timezone
from urllib.parse import parse_qs, unquote, urlsplit

from boto3 import client
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from aws_free_plan import FreePlanRequired, require_free_plan
from aws_pipeline import dispatch, key, owned_lookup, respond, stores, web_owner
from copilot import MODEL_ID, answer

LOG = logging.getLogger(__name__)
DAILY_QUERIES = 12
READ_ROUTES = {
    "": ("", None), "process-map": ("/process-map", None), "variants": ("/variants", None),
    "insights": ("/insights", None), "bottlenecks": ("/bottlenecks", None),
    "cases": ("/cases/{caseId}", "caseId"),
    "conformance": ("/conformance/{evaluationId}", "evaluationId"),
}


class RequestFailure(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def reserve_query(table, subject):
    date = datetime.now(timezone.utc).date().isoformat()
    try:
        table.update_item(
            Key=key("copilotQuota", f"{subject}#{date}"),
            UpdateExpression="ADD #count :one",
            ConditionExpression="attribute_not_exists(#count) OR #count < :limit",
            ExpressionAttributeNames={"#count": "requests"},
            ExpressionAttributeValues={":one": 1, ":limit": DAILY_QUERIES},
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            raise RequestFailure(429, "Ya usaste las 12 consultas del copiloto de hoy.") from exc
        raise


def handler(event, context):
    try:
        owner = web_owner(event)
        if owner is None:
            raise RequestFailure(401, "Inicia sesión.")
        analysis_id = event["pathParameters"]["analysisId"]
        table, _, _ = stores()
        owned_lookup(table, "run", analysis_id, owner)
        body = json.loads(event.get("body") or "{}")
        if not isinstance(body, dict):
            raise RequestFailure(400, "Se requiere un objeto JSON.")
        question = body.get("question")
        evaluation = body.get("evaluationId")
        if not isinstance(question, str) or not 1 <= len(question.strip()) <= 500:
            raise RequestFailure(400, "Escribe una pregunta de hasta 500 caracteres.")
        if evaluation is not None and (not isinstance(evaluation, str) or not re.fullmatch(r"[a-f0-9]{64}", evaluation)):
            raise RequestFailure(400, "Identificador de evaluación inválido.")

        def read(path):
            target = urlsplit(path)
            parts = target.path.split("/")[1:]
            if parts[:2] != ["analyses", analysis_id] or len(parts) > 4:
                raise ValueError("Ruta de evidencia inválida.")
            name = parts[2] if len(parts) > 2 else ""
            suffix, parameter = READ_ROUTES[name]
            args = {"analysisId": analysis_id}
            if parameter:
                args[parameter] = unquote(parts[3])
            status, data = dispatch({
                "routeKey": "GET /analyses/{analysisId}" + suffix, "pathParameters": args,
                "queryStringParameters": {k: v[0] for k, v in parse_qs(target.query).items()},
            }, owner=owner)
            if status != 200:
                raise RequestFailure(status, data.get("message", "La evidencia no está disponible."))
            return data

        def invoke(payload):
            require_free_plan()
            reserve_query(table, owner)
            if payload.get("modelId") != MODEL_ID:
                raise ValueError("Modelo inválido.")
            return client("bedrock-runtime", region_name=os.environ["AWS_REGION"], config=Config(
                connect_timeout=3, read_timeout=12, retries={"total_max_attempts": 1},
            )).converse(**payload)

        return respond(200, answer(question.strip(), analysis_id, invoke, read, evaluation_id=evaluation))
    except RequestFailure as exc:
        status, message = exc.status, str(exc)
    except FreePlanRequired as exc:
        status, message = 503, str(exc)
    except KeyError:
        status, message = 404, "Análisis o evidencia no disponible."
    except ValueError:
        status, message = 422, "No se pudo responder la pregunta con este análisis."
    except (BotoCoreError, ClientError) as exc:
        LOG.warning("Copilot AWS request failed: %s", type(exc).__name__)
        status, message = 503, "El copiloto no está disponible en este momento."
    return respond(status, {"errorCode": "copilotRequest", "message": message, "traceId": context.aws_request_id})
