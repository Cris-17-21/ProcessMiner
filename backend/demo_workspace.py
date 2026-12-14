"""Run the full analysis journey against a local CSV."""
import argparse
import json
from pathlib import Path

from .engines.engine import REQUIRED
from .local_workspace import LocalWorkspace


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", type=Path, nargs="?", default=Path("datasets/demo_purchases.csv"))
    parser.add_argument("--source-timezone")
    args = parser.parse_args()
    workspace = LocalWorkspace()
    project_id = workspace.create_project("Local demo")["projectId"]
    upload = workspace.upload_csv(project_id, args.csv.read_bytes())
    mapping = workspace.save_mapping(
        upload["datasetId"], upload["datasetVersion"],
        {column: column for column in REQUIRED}, args.source_timezone,
    )
    analysis_id = workspace.start_analysis(project_id, **mapping)["analysisId"]
    insights = workspace.get_insights(analysis_id)
    evidence = insights["items"][0]["caseIds"][0] if insights["items"] else None
    print(json.dumps({
        "analysis": workspace.get_analysis(analysis_id),
        "processMap": workspace.get_process_map(analysis_id),
        "variants": workspace.get_variants(analysis_id),
        "insights": insights,
        "exampleCase": workspace.get_case(analysis_id, evidence) if evidence else None,
    }, allow_nan=False))


if __name__ == "__main__":
    main()
