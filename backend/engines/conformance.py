"""Evaluate explicit conformance rules against sorted case traces."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    kind: str
    activity: str
    before: str | None = None

    @classmethod
    def parse(cls, raw):
        if not isinstance(raw, dict):
            raise ValueError("Cada regla debe ser un objeto.")
        kind = raw.get("type")
        if kind not in ("required", "precedes"):
            raise ValueError("Selecciona un tipo de regla válido.")
        activity = raw.get("activity")
        if not isinstance(activity, str) or not activity.strip():
            raise ValueError("Selecciona la actividad de la regla.")
        if kind == "required":
            return cls(kind, activity)
        before = raw.get("before")
        if not isinstance(before, str) or not before.strip() or before == activity:
            raise ValueError("Selecciona dos actividades distintas para la regla de orden.")
        return cls(kind, activity, before)

    def violation(self, trace):
        """Return status and evidence for the first violating target event."""
        if self.kind == "required":
            if any(event["activity"] == self.activity for event in trace):
                return "passed", {}
            return "failed", {"reason": "missingActivity", "activity": self.activity}

        seen_before = False
        for event in trace:
            if event["activity"] == self.before:
                seen_before = True
            elif event["activity"] == self.activity:
                if seen_before:
                    return "passed", {}
                return "failed", {
                    "reason": "missingPredecessor", "activity": self.activity,
                    "before": self.before, "sourceOrder": event.get("sourceOrder", event.get("_source_order")),
                    "timestamp": event["timestamp"],
                }
        return "notApplicable", {}


def evaluate(cases, raw_rules):
    if not isinstance(raw_rules, list) or not 1 <= len(raw_rules) <= 20:
        raise ValueError("Define entre 1 y 20 reglas.")
    rules = [Rule.parse(raw) for raw in raw_rules]
    results = []
    for rule in rules:
        counts = {"passed": 0, "failed": 0, "notApplicable": 0}
        violations = []
        for case_id, trace in cases.items():
            status, evidence = rule.violation(trace)
            counts[status] += 1
            if status == "failed":
                violations.append({"caseId": case_id, **evidence})
        results.append({
            **counts, "totalCases": len(cases), "applicableCases": counts["passed"] + counts["failed"],
            "violations": sorted(violations, key=lambda item: item["caseId"]),
        })
    return results
