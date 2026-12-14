"""In-memory workspace for exercising the analysis contract locally."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from zoneinfo import ZoneInfo

from .engines.conformance import evaluate
from .engines.evidence import (
    bottleneck_rows, case_detail, group_events, rank_bottlenecks, repeated_activity_insights,
)
from .engines.simulation import simulate_transfer
from .engines.engine import ENGINE_VERSION, analyze_events, load_csv


class LocalWorkspace:
    def __init__(self):
        self.projects = {}
        self.datasets = {}
        self.runs = {}

    def create_project(self, name):
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Project name is required")
        project = {"projectId": uuid4().hex, "name": name}
        self.projects[project["projectId"]] = project
        return project

    def upload_csv(self, project_id, content):
        self.projects[project_id]
        dataset_id = uuid4().hex
        version = hashlib.sha256(content).hexdigest()
        self.datasets[dataset_id] = {
            "projectId": project_id, "datasetVersion": version, "content": bytes(content),
            "configurations": {},
        }
        return {"datasetId": dataset_id, "datasetVersion": version}

    def save_mapping(self, dataset_id, dataset_version, mapping, source_timezone=None):
        dataset = self.datasets[dataset_id]
        if dataset["datasetVersion"] != dataset_version:
            raise ValueError("Dataset version does not match")
        zone = ZoneInfo(source_timezone) if source_timezone else None
        config = {"mapping": dict(mapping), "sourceTimezone": source_timezone}
        config_hash = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()
        with TemporaryDirectory() as directory:
            path = Path(directory) / "source.csv"
            path.write_bytes(dataset["content"])
            events, quality = load_csv(path, mapping, source_timezone=zone)
        dataset["configurations"][config_hash] = (events, quality)
        return {"datasetId": dataset_id, "datasetVersion": dataset_version, "configHash": config_hash}

    def start_analysis(self, project_id, datasetId, datasetVersion, configHash):
        dataset = self.datasets[datasetId]
        if dataset["projectId"] != project_id or dataset["datasetVersion"] != datasetVersion:
            raise ValueError("Dataset does not belong to the requested project and version")
        events, quality = dataset["configurations"][configHash]
        analysis_id = uuid4().hex
        result = analyze_events(events, quality)
        cases = group_events(events)
        self.runs[analysis_id] = {
            "identity": {"analysisId": analysis_id, "datasetVersion": datasetVersion,
                         "configHash": configHash, "engineVersion": ENGINE_VERSION},
            "result": result, "events": cases,
            "bottlenecks": bottleneck_rows(result["edges"], cases),
        }
        return {"analysisId": analysis_id, "status": "queued"}

    def get_analysis(self, analysis_id):
        run = self.runs[analysis_id]
        return {**run["identity"], "status": "succeeded",
                "summary": run["result"]["summary"], "quality": run["result"]["quality"]}

    def get_process_map(self, analysis_id):
        run = self.runs[analysis_id]
        return {**run["identity"], "nodes": run["result"]["nodes"], "edges": run["result"]["edges"]}

    def get_variants(self, analysis_id):
        return self.runs[analysis_id]["result"]["variants"]

    def get_case(self, analysis_id, case_id):
        run = self.runs[analysis_id]
        return {**run["identity"], **case_detail(case_id, run["events"][case_id])}

    def get_insights(self, analysis_id):
        run = self.runs[analysis_id]
        return {**run["identity"], "items": repeated_activity_insights(run["events"])}


    def get_bottlenecks(self, analysis_id, sort):
        run = self.runs[analysis_id]
        return {**run["identity"], "sort": sort, "items": rank_bottlenecks(run["bottlenecks"], sort)}


    def evaluate_conformance(self, analysis_id, rules):
        run = self.runs[analysis_id]
        return {**run["identity"], "results": evaluate(run["events"], rules)}



    def simulate(self, analysis_id, source, target, count):
        run = self.runs[analysis_id]
        return {**run["identity"], **simulate_transfer(run["result"]["variants"], source, target, count)}
