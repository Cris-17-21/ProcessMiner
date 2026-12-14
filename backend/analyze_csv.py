"""Analyze a CSV and emit a single JSON document."""
import argparse
import csv
import json
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from engines.engine import analyze_events, load_csv


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("csv_path", nargs="?", type=Path,
                        default=Path(__file__).resolve().parents[1] / "datasets/demo_purchases.csv")
    parser.add_argument("--source-timezone", help="IANA zone for timestamps without an offset")
    args = parser.parse_args()
    try:
        zone = ZoneInfo(args.source_timezone) if args.source_timezone else None
        result = analyze_events(*load_csv(args.csv_path, source_timezone=zone))
    except (ValueError, OSError, csv.Error, ZoneInfoNotFoundError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 1
    print(json.dumps(result, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
