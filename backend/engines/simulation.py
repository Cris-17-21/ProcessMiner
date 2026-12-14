"""Compare observed variant frequencies with a hypothetical reassignment."""
from math import fsum


def simulate_transfer(variants, source, target, count):
    if any(type(index) is not int or not 0 <= index < len(variants) for index in (source, target)):
        raise ValueError("Selecciona dos variantes disponibles.")
    if source == target:
        raise ValueError("Selecciona variantes distintas.")
    if type(count) is not int or not 0 <= count <= variants[source]["frequency"]:
        raise ValueError("La cantidad debe ser un entero entre cero y los casos de origen.")

    case_count = sum(variant["frequency"] for variant in variants)
    before = fsum(variant["frequency"] * variant["meanDurationSeconds"] for variant in variants) / case_count
    rows = []
    for index, variant in enumerate(variants):
        observed = variant["frequency"]
        simulated = observed - count if index == source else observed + count if index == target else observed
        rows.append({
            "variantIndex": index, "activities": variant["activities"],
            "observedCases": observed, "simulatedCases": simulated,
            "meanDurationSeconds": variant["meanDurationSeconds"],
        })
    after = fsum(row["simulatedCases"] * row["meanDurationSeconds"] for row in rows) / case_count
    # Use the difference between the two affected variants for a stable signed delta.
    delta = count * (variants[target]["meanDurationSeconds"] - variants[source]["meanDurationSeconds"]) / case_count
    return {
        "caseCount": case_count,
        "sourceIndex": source, "targetIndex": target, "transferredCases": count,
        "baselineMeanSeconds": before, "scenarioMeanSeconds": after,
        "deltaSeconds": delta, "deltaPercent": delta / before * 100 if before else None,
        "variants": rows,
    }
