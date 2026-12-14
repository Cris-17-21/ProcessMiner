"""Serve the demo and sign its AWS requests from a loopback-only process."""
import argparse
import json
import mimetypes
import os
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, unquote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .copilot import answer as copilot_answer

REGION = "us-east-2"
PROFILE = "default"
STACK = "processminer-smoke"
MAX_CSV_BYTES = 10 * 1024 * 1024
ROUTES = {
    "GET": re.compile(r"/analyses/[a-f0-9]{32}(?:/(?:process-map|variants|insights|bottlenecks|conformance/[a-f0-9]{64}|cases/[^/]+))?"),
    "POST": re.compile(
        r"/(?:projects(?:/[a-f0-9]{32}/(?:datasets/upload-url|analyses))?"
        r"|datasets/[a-f0-9]{32}/mapping|analyses/[a-f0-9]{32}/conformance)"
    ),
}


class BridgeError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def aws(*args, region=REGION):
    command = ["aws", *args, "--profile", PROFILE, "--region", region, "--no-cli-pager"]
    env = {**os.environ, "AWS_MAX_ATTEMPTS": "1"}
    reply = subprocess.run(command, capture_output=True, text=True, timeout=25, env=env)
    if reply.returncode:
        raise BridgeError(503, "AWS no está disponible. Verifica la sesión CLI y el permiso solicitado.")
    return reply.stdout


def require_free_plan():
    status = aws(
        "freetier", "get-account-plan-state",
        "--query", "[accountPlanType,accountPlanStatus]", "--output", "json",
        region="us-east-1",
    )
    if json.loads(status) != ["FREE", "ACTIVE"]:
        raise BridgeError(403, "La demo AWS requiere un plan Free activo.")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@dataclass
class Upload:
    url: str
    headers: dict[str, str]
    expires: datetime
    size: int


class AwsBridge(HTTPServer):
    def __init__(self, port, web_root):
        require_free_plan()
        outputs = json.loads(aws(
            "cloudformation", "describe-stacks", "--stack-name", STACK,
            "--query", "Stacks[0].Outputs", "--output", "json",
        ))
        values = {item["OutputKey"]: item["OutputValue"] for item in outputs}
        self.api_url = values["ApiUrl"]
        self.bucket = values["ArtifactBucket"]
        if not re.fullmatch(r"https://[a-z0-9]+\.execute-api\.us-east-2\.amazonaws\.com", self.api_url):
            raise BridgeError(503, "El stack devolvió una dirección API inesperada.")
        self.web_root = web_root
        self.uploads: dict[str, Upload] = {}
        self.copilot_calls = 0
        self.credentials = None
        self.session_expiry = datetime.min.replace(tzinfo=timezone.utc)
        super().__init__(("127.0.0.1", port), Handler)

    def credential_config(self):
        now = datetime.now(timezone.utc)
        if not self.credentials or (self.session_expiry - now).total_seconds() < 60:
            self.credentials = json.loads(aws("configure", "export-credentials", "--format", "process"))
            self.session_expiry = datetime.fromisoformat(self.credentials["Expiration"])
        credentials = self.credentials
        return {
            "user": credentials["AccessKeyId"] + ":" + credentials["SecretAccessKey"],
            "header": "x-amz-security-token: " + credentials["SessionToken"],
            "aws-sigv4": f"aws:amz:{REGION}:execute-api",
        }

    def forward(self, method, route, body):
        config = {**self.credential_config(), "url": self.api_url + route}
        lines = [f"{key} = {json.dumps(value)}" for key, value in config.items()]
        if body is not None:
            lines.append('header = "Content-Type: application/json"')
            lines.append("data-binary = " + json.dumps(body))
        reply = subprocess.run(
            ["curl", "-q", "--silent", "--show-error", "--max-time", "20", "--config", "-",
             "--request", method, "--write-out", "\n%{http_code}"],
            input="\n".join(lines), text=True, capture_output=True, timeout=25,
        )
        if reply.returncode:
            raise BridgeError(502, "No se pudo conectar con la API de AWS.")
        payload, status = reply.stdout.rsplit("\n", 1)
        return int(status), json.loads(payload)

    def ask_copilot(self, analysis_id, question, evaluation_id=None):
        require_free_plan()

        def read(path):
            status, payload = self.forward("GET", path, None)
            if status != 200:
                raise BridgeError(status, payload.get("message", "No se pudo leer la evidencia."))
            return payload

        def invoke(payload):
            if self.copilot_calls >= 12:
                raise BridgeError(429, "Se alcanzó el límite de 12 consultas de esta sesión local.")
            self.copilot_calls += 1
            with NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".json") as request:
                json.dump(payload, request)
                request.flush()
                return json.loads(aws(
                    "bedrock-runtime", "converse", "--cli-input-json", "file://" + request.name,
                    "--output", "json",
                ))

        try:
            return copilot_answer(question, analysis_id, invoke, read, evaluation_id=evaluation_id)
        except ValueError as exc:
            raise BridgeError(422, str(exc)) from exc

    def register_upload(self, payload, size):
        url = urlsplit(payload["uploadUrl"])
        expected = f"{self.bucket}.s3.{REGION}.amazonaws.com"
        if url.scheme != "https" or url.netloc != expected or not url.path.startswith("/uploads/"):
            raise BridgeError(502, "AWS devolvió una URL de carga inesperada.")
        now = datetime.now(timezone.utc)
        self.uploads = {key: ticket for key, ticket in self.uploads.items() if ticket.expires > now}
        identifier = payload["datasetId"]
        self.uploads[identifier] = Upload(
            payload["uploadUrl"], payload["headers"],
            datetime.fromisoformat(payload["expiresAt"]), size,
        )
        return {**payload, "uploadUrl": f"http://127.0.0.1:{self.server_port}/uploads/{identifier}"}

    def upload(self, identifier, data):
        ticket = self.uploads.get(identifier)
        if not ticket or ticket.expires <= datetime.now(timezone.utc):
            raise BridgeError(404, "La autorización de carga expiró.")
        if len(data) != ticket.size:
            raise BridgeError(400, "El tamaño del CSV no coincide con la solicitud.")
        try:
            with build_opener(NoRedirect()).open(
                Request(ticket.url, data=data, headers=ticket.headers, method="PUT"), timeout=25
            ):
                pass
        except (HTTPError, URLError) as exc:
            raise BridgeError(502, "S3 rechazó la carga del CSV.") from exc
        del self.uploads[identifier]


class Handler(BaseHTTPRequestHandler):
    def write_response(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def json_response(self, status, payload):
        self.write_response(status, json.dumps(payload).encode(), "application/json")

    def body(self, limit):
        length = int(self.headers.get("Content-Length", 0))
        if not 0 < length <= limit:
            raise BridgeError(400, "Tamaño de solicitud inválido.")
        self.connection.settimeout(10)
        data = self.rfile.read(length)
        if len(data) != length:
            raise BridgeError(400, "Solicitud incompleta.")
        return data

    def handle_request(self):
        origin = f"http://127.0.0.1:{self.server.server_port}"
        try:
            if self.headers.get("Host") != urlsplit(origin).netloc or (
                self.headers.get("Origin") not in (None, origin)
            ):
                raise BridgeError(403, "Abre la demo desde su dirección local.")
            target = urlsplit(self.path)
            path = target.path
            if path.startswith("/api/"):
                self.api_request(path[4:], target.query)
            elif self.command == "GET":
                self.static_request(path)
            else:
                raise BridgeError(404, "Ruta no disponible.")
        except BridgeError as exc:
            self.json_response(exc.status, {"message": str(exc)})
        except (ValueError, KeyError, TimeoutError, subprocess.TimeoutExpired):
            self.json_response(502, {"message": "El puente no pudo completar la solicitud."})

    def api_request(self, path, query):
        if self.command == "GET" and path == "/capabilities":
            return self.json_response(200, {"copilot": True})
        copilot_match = re.fullmatch(r"/analyses/([a-f0-9]{32})/copilot", path)
        if self.command == "POST" and copilot_match:
            if self.headers.get_content_type() != "application/json":
                raise BridgeError(415, "Se requiere application/json.")
            payload = json.loads(self.body(4096))
            question = payload.get("question") if isinstance(payload, dict) else None
            if not isinstance(question, str) or not 1 <= len(question.strip()) <= 500:
                raise BridgeError(400, "Escribe una pregunta de hasta 500 caracteres.")
            evaluation_id = payload.get("evaluationId")
            if evaluation_id is not None and (
                not isinstance(evaluation_id, str) or not re.fullmatch(r"[a-f0-9]{64}", evaluation_id)
            ):
                raise BridgeError(400, "Identificador de evaluación inválido.")
            return self.json_response(
                200, self.server.ask_copilot(copilot_match[1], question.strip(), evaluation_id),
            )

        upload_match = re.fullmatch(r"/uploads/([a-f0-9]{32})", path)
        if self.command == "PUT" and upload_match:
            identifier = upload_match[1]
            self.server.upload(identifier, self.body(MAX_CSV_BYTES))
            return self.json_response(200, {"datasetId": identifier})

        routes = ROUTES.get(self.command)
        if not routes or not routes.fullmatch(path):
            raise BridgeError(404, "Ruta AWS no disponible en la demo.")
        body = None
        if self.command == "POST":
            if self.headers.get_content_type() != "application/json":
                raise BridgeError(415, "Se requiere application/json.")
            payload = json.loads(self.body(65536))
            if not isinstance(payload, dict):
                raise BridgeError(400, "Se requiere un objeto JSON.")
            if path == "/projects" or path.endswith("/conformance"):
                require_free_plan()
            body = json.dumps(payload, ensure_ascii=True, separators=(",", ":"))
        if path.endswith("/bottlenecks"):
            sort = parse_qs(query).get("sort", ["median"])[0]
            if sort not in {"median", "total"}:
                raise BridgeError(400, "Ranking inválido.")
            path += "?sort=" + sort
        status, result = self.server.forward(self.command, path, body)
        if status == 201 and path.endswith("/upload-url"):
            result = self.server.register_upload(result, payload["sizeBytes"])
        self.json_response(status, result)

    def static_request(self, path):
        root = self.server.web_root
        file = (root / unquote(path).lstrip("/")).resolve() if path != "/" else root / "index.html"
        if not file.is_relative_to(root) or not file.is_file():
            raise BridgeError(404, "Archivo no encontrado.")
        content_type = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        self.write_response(200, file.read_bytes(), content_type)

    do_GET = do_POST = do_PUT = handle_request


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=4300)
    parser.add_argument("--web-root", type=Path, default=Path("frontend/dist/processminer/browser"))
    args = parser.parse_args()
    root = args.web_root.resolve()
    if not (root / "index.html").is_file():
        parser.error("Compila el frontend con npm run build antes de iniciar el puente.")
    try:
        with AwsBridge(args.port, root) as bridge:
            print(f"ProcessMiner AWS demo: http://127.0.0.1:{bridge.server_port}", flush=True)
            bridge.serve_forever()
    except BridgeError as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
