"""Deterministic process mining over event logs; no cloud dependencies."""
from __future__ import annotations

import csv
import json
import math
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from statistics import mean, median
from typing import Iterable, Mapping, Any

ENGINE_VERSION = "0.1.0"
REQUIRED = ("case_id", "activity", "timestamp")


def _parse_timestamp(value: str, source_timezone: ZoneInfo | None) -> tuple[datetime, bool]:
    raw = value.strip()
    if not raw:
        raise ValueError("timestamp is empty")
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("timestamp must be ISO-8601; ambiguous dates are not guessed") from exc
    missing_offset = parsed.tzinfo is None
    if missing_offset:
        if source_timezone is None:
            raise ValueError("timestamp without offset requires a source timezone")
        candidates = [
            parsed.replace(tzinfo=source_timezone, fold=fold).astimezone(timezone.utc)
            for fold in (0, 1)
        ]
        if candidates[0] != candidates[1]:
            raise ValueError("ambiguous or nonexistent local timestamp; provide an explicit offset")
        parsed = candidates[0]
    return parsed.astimezone(timezone.utc), missing_offset


def normalize_events(rows: Iterable[Mapping[str, Any]], mapping: Mapping[str, str] | None = None, *, source_timezone: ZoneInfo | None = None) -> tuple[list[dict], dict]:
    """Map source headers and validate rows. Invalid rows are reported, never silently dropped."""
    mapping = {key: key for key in REQUIRED} if mapping is None else mapping
    missing = [key for key in REQUIRED if not mapping.get(key)]
    if missing:
        raise ValueError(f"missing required mapping(s): {', '.join(missing)}")
    events, errors = [], []
    timezone_unknown = 0
    for row_num, row in enumerate(rows, 1):
        try:
            if None in row or any(value is None for value in row.values()):
                raise ValueError("row does not match the CSV header")
            case_id = str(row.get(mapping["case_id"], "")).strip()
            activity = str(row.get(mapping["activity"], "")).strip()
            if not case_id or not activity:
                raise ValueError("case_id and activity must be non-empty")
            timestamp, missing_offset = _parse_timestamp(str(row.get(mapping["timestamp"], "")), source_timezone)
            timezone_unknown += int(missing_offset)
            event = {"case_id": case_id, "activity": activity, "timestamp": timestamp.isoformat().replace("+00:00", "Z"), "_dt": timestamp, "_source_order": row_num}
            for optional in ("resource", "event_id", "cost", "lifecycle"):
                source = mapping.get(optional)
                if source and row.get(source) not in (None, ""):
                    event[optional] = row[source]
            events.append(event)
        except (ValueError, TypeError) as exc:
            errors.append({"row": row_num, "error": str(exc)})
    return events, {"inputRows": len(events) + len(errors), "validRows": len(events), "invalidRows": len(errors), "timezoneMissingOffsetRows": timezone_unknown, "errors": errors}


def load_csv(path: str | Path, mapping: Mapping[str, str] | None = None, *, source_timezone: ZoneInfo | None = None) -> tuple[list[dict], dict]:
    with open(path, "r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if not reader.fieldnames:
            raise ValueError("CSV has no header row")
        headers = reader.fieldnames
        if len(set(headers)) != len(headers) or any(not header.strip() for header in headers):
            raise ValueError("CSV headers must be non-empty and unique")
        columns = mapping.values() if mapping is not None else REQUIRED
        missing = sorted(set(columns) - set(headers))
        if missing:
            raise ValueError(f"CSV missing mapped columns: {', '.join(missing)}")
        return normalize_events(reader, mapping, source_timezone=source_timezone)


def analyze(rows: Iterable[Mapping[str, Any]], mapping: Mapping[str, str] | None = None) -> dict:
    return analyze_events(*normalize_events(rows, mapping))


def analyze_events(events: list[dict], quality: dict) -> dict:
    """Analyze normalized events with their original validation report."""
    by_case: dict[str, list[dict]] = defaultdict(list)
    for event in events:
        by_case[event["case_id"]].append(event)
    for trace in by_case.values():
        trace.sort(key=lambda event: (event["_dt"], event["_source_order"]))

    node_occurrences, node_cases = Counter(), defaultdict(set)
    edge_freq, edge_cases, edge_gaps = Counter(), defaultdict(set), defaultdict(list)
    variant_cases: dict[tuple[str, ...], list[float]] = defaultdict(list)
    case_durations: list[float] = []
    repeated_cases = set()
    for case_id, trace in by_case.items():
        acts = [e["activity"] for e in trace]
        for activity in acts:
            node_occurrences[activity] += 1
            node_cases[activity].add(case_id)
        if len(set(acts)) < len(acts):
            repeated_cases.add(case_id)
        duration = (trace[-1]["_dt"] - trace[0]["_dt"]).total_seconds() if len(trace) > 1 else 0.0
        case_durations.append(duration)
        variant_cases[tuple(acts)].append(duration)
        for left, right in zip(trace, trace[1:]):
            key = (left["activity"], right["activity"])
            gap = (right["_dt"] - left["_dt"]).total_seconds()
            edge_freq[key] += 1
            edge_cases[key].add(case_id)
            edge_gaps[key].append(gap)

    variants = []
    total_cases = len(by_case)
    for activities, durations in sorted(variant_cases.items(), key=lambda item: (-len(item[1]), item[0])):
        variants.append({"activities": list(activities), "frequency": len(durations), "proportion": len(durations) / total_cases if total_cases else 0.0,
                         "meanDurationSeconds": mean(durations) if durations else None, "medianDurationSeconds": median(durations) if durations else None})
    edges = []
    for (source, target), frequency in sorted(edge_freq.items()):
        gaps = edge_gaps[(source, target)]
        edges.append({"source": source, "target": target, "frequency": frequency, "caseCount": len(edge_cases[(source, target)]),
                      "meanIntervalSeconds": mean(gaps), "medianIntervalSeconds": median(gaps), "totalIntervalSeconds": sum(gaps)})
    nodes = [{"id": name, "occurrences": count, "caseCount": len(node_cases[name])} for name, count in sorted(node_occurrences.items())]
    summary = {"caseCount": total_cases, "eventCount": len(events), "completeCases": None,
               "completionDefinition": "No explicit end activity was configured; durations are observed first-to-last event, not guaranteed final cycle time.",
               "meanObservedDurationSeconds": mean(case_durations) if case_durations else None,
               "medianObservedDurationSeconds": median(case_durations) if case_durations else None,
               "reworkCaseCount": len(repeated_cases), "reworkCaseProportion": len(repeated_cases) / total_cases if total_cases else 0.0,
               "reworkDefinition": "Cases containing a repeated activity; this is a signal, not a judgment of illegitimate work."}
    result = {"engineVersion": ENGINE_VERSION, "summary": summary, "quality": quality, "nodes": nodes, "edges": edges, "variants": variants}
    # Guard API-ready results against invalid JSON numbers.
    json.dumps(result, allow_nan=False)
    return result
