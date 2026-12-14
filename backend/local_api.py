"""Loopback-only HTTP adapter for the ProcessMiner demo."""
import argparse
import json
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, unquote, urlsplit
from uuid import uuid4

from .local_workspace import LocalWorkspace

MAX_BYTES = 10 * 1024 * 1024


class Handler(BaseHTTPRequestHandler):
    def send_json(self, status, payload):
        data = json.dumps(payload, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def body(self, limit):
        size = int(self.headers.get("Content-Length", 0))
        if not 0 < size <= limit:
            raise ValueError(f"Body size must be between 1 and {limit} bytes")
        data = self.rfile.read(size)
        if len(data) != size:
            raise ValueError("Incomplete request body")
        return data

    def json_body(self):
        data = json.loads(self.body(65536))
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON object")
        return data

    def dispatch(self):
        parts = [unquote(part) for part in urlsplit(self.path).path.strip("/").split("/")]
        workspace = self.server.workspace
        match self.command, parts:
            case "GET", ["projects"]:
                return 200, list(workspace.projects.values())
            case "POST", ["projects"]:
                return 201, workspace.create_project(self.json_body().get("name"))
            case "POST", ["projects", project_id, "datasets", "upload-url"]:
                workspace.projects[project_id]
                body = self.json_body()
                size = body.get("sizeBytes")
                if (body.get("contentType") != "text/csv" or type(size) is not int
                        or not 0 < size <= MAX_BYTES or not isinstance(body.get("fileName"), str)
                        or not body["fileName"].strip()):
                    raise ValueError("Expected fileName, text/csv and sizeBytes within 10 MiB")
                dataset_id, version = uuid4().hex, uuid4().hex
                expires = datetime.now(timezone.utc) + timedelta(minutes=15)
                self.server.uploads[dataset_id] = (project_id, version, size, expires)
                return 201, {
                    "datasetId": dataset_id, "datasetVersion": version,
                    "uploadUrl": f"http://127.0.0.1:{self.server.server_port}/uploads/{dataset_id}",
                    "method": "PUT", "headers": {"Content-Type": "text/csv"},
                    "expiresAt": expires.isoformat(),
                }
            case "PUT", ["uploads", dataset_id]:
                project_id, version, size, expires = self.server.uploads[dataset_id]
                if datetime.now(timezone.utc) >= expires:
                    raise ValueError("Upload ticket expired")
                if self.headers.get_content_type() != "text/csv":
                    raise ValueError("Expected text/csv")
                if int(self.headers.get("Content-Length", 0)) != size:
                    raise ValueError("Uploaded size does not match ticket")
                content = self.body(size)
                workspace.datasets[dataset_id] = {
                    "projectId": project_id, "datasetVersion": version, "content": content,
                    "configurations": {},
                }
                del self.server.uploads[dataset_id]
                return 200, {"datasetId": dataset_id, "datasetVersion": version}
            case "POST", ["datasets", dataset_id, "mapping"]:
                body = self.json_body()
                mapping = body.get("mapping")
                zone = body.get("sourceTimezone")
                if not isinstance(mapping, dict) or any(
                    not isinstance(value, str) or not value.strip() for value in mapping.values()
                ) or (zone is not None and not isinstance(zone, str)):
                    raise ValueError("Expected a column mapping and an optional source timezone")
                return 200, workspace.save_mapping(dataset_id, body.get("datasetVersion"), mapping, zone)
            case "POST", ["projects", project_id, "analyses"]:
                body = self.json_body()
                fields = ("datasetId", "datasetVersion", "configHash")
                if any(not isinstance(body.get(field), str) or not body[field] for field in fields):
                    raise ValueError("Expected datasetId, datasetVersion and configHash")
                return 202, workspace.start_analysis(project_id, **{key: body[key] for key in fields})
            case "GET", ["analyses", analysis_id]:
                return 200, workspace.get_analysis(analysis_id)
            case "GET", ["analyses", analysis_id, "process-map"]:
                return 200, workspace.get_process_map(analysis_id)
            case "GET", ["analyses", analysis_id, "variants"]:
                return 200, workspace.get_variants(analysis_id)
            case "GET", ["analyses", analysis_id, "bottlenecks"]:
                sort = parse_qs(urlsplit(self.path).query).get("sort", ["median"])[0]
                return 200, workspace.get_bottlenecks(analysis_id, sort)
            case "POST", ["analyses", analysis_id, "simulations"]:
                data = self.json_body()
                return 200, workspace.simulate(
                    analysis_id, data.get("sourceIndex"), data.get("targetIndex"), data.get("caseCount"),
                )
            case "POST", ["analyses", analysis_id, "conformance"]:
                return 200, workspace.evaluate_conformance(analysis_id, self.json_body().get("rules"))
            case "GET", ["analyses", analysis_id, "insights"]:
                return 200, workspace.get_insights(analysis_id)
            case "GET", ["analyses", analysis_id, "cases", case_id]:
                return 200, workspace.get_case(analysis_id, case_id)
            case _:
                raise KeyError("Route not found")

    def handle_request(self):
        import csv
        from zoneinfo import ZoneInfoNotFoundError

        try:
            status, payload = self.dispatch()
        except ZoneInfoNotFoundError:
            status, code, message = 400, "invalidRequest", "Unknown source timezone"
        except KeyError:
            status, code, message = 404, "notFound", "Resource or route not found"
        except (ValueError, csv.Error) as exc:
            status, code, message = 400, "invalidRequest", str(exc)
        else:
            self.send_json(status, payload)
            return
        self.send_json(status, {"errorCode": code, "message": message, "traceId": uuid4().hex})

    do_GET = do_POST = do_PUT = handle_request


def make_server(port):
    server = HTTPServer(("127.0.0.1", port), Handler)
    server.workspace = LocalWorkspace()
    server.uploads = {}
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8000)
    with make_server(parser.parse_args().port) as server:
        print(f"ProcessMiner local: http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()
