"""Simulate the procurement transfer against the original analyzed CSV."""
from copy import deepcopy

import pytest

from test_bottlenecks import ROOT, analyze_csv


def test_purchase_transfer_matches_expected_counterfactual():
    workspace, analysis_id = analyze_csv((ROOT / "datasets/demo_purchases.csv").read_bytes())
    observed = deepcopy(workspace.get_variants(analysis_id))
    by_count = {variant["frequency"]: i for i, variant in enumerate(observed)}
    report = workspace.simulate(analysis_id, by_count[250], by_count[700], 100)
    assert report["analysisId"] == analysis_id
    assert report["caseCount"] == 1000
    assert report["baselineMeanSeconds"] / 3600 == pytest.approx(13.85)
    assert report["scenarioMeanSeconds"] / 3600 == pytest.approx(11.45)
    assert report["deltaSeconds"] / 3600 == pytest.approx(-2.4)
    assert report["deltaPercent"] == pytest.approx(-17.32852, rel=1e-6)
    assert {row["observedCases"]: row["simulatedCases"] for row in report["variants"]} == {
        700: 800, 250: 150, 50: 50,
    }
    assert workspace.get_variants(analysis_id) == observed

    baseline = workspace.simulate(analysis_id, by_count[250], by_count[700], 0)
    assert baseline["scenarioMeanSeconds"] == baseline["baselineMeanSeconds"]
    full = workspace.simulate(analysis_id, by_count[250], by_count[700], 250)
    assert full["variants"][by_count[250]]["simulatedCases"] == 0


@pytest.mark.parametrize("source,target,count", [(0, 1, -1), (1, 0, 251), (1, 1, 1),
                                               (9, 0, 1), (1, 0, 0.5), (1, 0, True)])
def test_invalid_transfer_is_rejected(source, target, count):
    workspace, analysis_id = analyze_csv((ROOT / "datasets/demo_purchases.csv").read_bytes())
    with pytest.raises(ValueError):
        workspace.simulate(analysis_id, source, target, count)
