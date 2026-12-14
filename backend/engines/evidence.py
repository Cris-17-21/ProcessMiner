"""Build case evidence from the normalized events used in an analysis."""
from collections import defaultdict


def group_events(events):
    cases = defaultdict(list)
    for event in events:
        cases[event["case_id"]].append(event)
    for trace in cases.values():
        trace.sort(key=lambda event: (event["_dt"], event["_source_order"]))
    return dict(cases)


def case_detail(case_id, trace):
    return {
        "caseId": case_id,
        "observedDurationSeconds": (trace[-1]["_dt"] - trace[0]["_dt"]).total_seconds(),
        "events": [
            {"activity": event["activity"], "timestamp": event["timestamp"],
             "sourceOrder": event["_source_order"]}
            for event in trace
        ],
    }


def repeated_activity_insights(cases):
    repeated = sorted(
        case_id for case_id, trace in cases.items()
        if len({event["activity"] for event in trace}) < len(trace)
    )
    if not repeated:
        return []
    return [{
        "id": "repeated-activities", "type": "activityRepetition", "severity": "info",
        "value": len(repeated), "unit": "cases", "denominator": len(cases),
        "description": "Cases with a repeated activity.", "caseIds": repeated,
    }]


def transition_evidence(cases):
    """Aggregate all occurrences of each transition by case."""
    transitions = defaultdict(dict)
    for case_id, trace in cases.items():
        for left, right in zip(trace, trace[1:]):
            key = (left["activity"], right["activity"])
            totals = transitions[key].setdefault(case_id, {
                "caseId": case_id, "occurrences": 0, "totalIntervalSeconds": 0,
            })
            totals["occurrences"] += 1
            totals["totalIntervalSeconds"] += (right["_dt"] - left["_dt"]).total_seconds()
    return transitions



def bottleneck_rows(edges, cases):
    evidence = transition_evidence(cases)
    return [
        {**edge, "cases": sorted(
            evidence[(edge["source"], edge["target"])].values(),
            key=lambda case: (-case["totalIntervalSeconds"], case["caseId"]),
        )}
        for edge in edges
    ]


def rank_bottlenecks(rows, sort):
    metrics = {"median": "medianIntervalSeconds", "total": "totalIntervalSeconds"}
    if sort not in metrics:
        raise ValueError("sort must be median or total")
    return sorted(rows, key=lambda edge: (-edge[metrics[sort]], edge["source"], edge["target"]))
