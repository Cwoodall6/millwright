"""Unit tests for dimension_audit and fillet_family."""
from __future__ import annotations

from agents.cad.checks.geometry import dimension_audit, fillet_family


def _summaries(holes=(), fillets=(), part="body"):
    return {part: {
        "holes":   [{"diameter_mm": d, "count": c} for d, c in holes],
        "fillets": [{"radius_mm": r, "count": c} for r, c in fillets],
    }}


def test_dimension_audit_passes_on_matching_holes():
    res = dimension_audit({
        "label": "audit", "severity": "blocker",
        "expectations": [{"id": "m3", "feature": "hole",
                          "diameter_mm": 3.2, "count": 2, "tol_mm": 0.05}],
        "summaries": _summaries(holes=[(3.2, 2)]),
    })
    assert res.passed is True
    assert res.evidence["n_expectations"] == 1


def test_dimension_audit_fails_on_diameter_drift():
    # PARAMS said 3.2 but the model produced 3.0 — the classic silent divergence.
    res = dimension_audit({
        "label": "audit", "severity": "blocker",
        "expectations": [{"id": "m3", "feature": "hole",
                          "diameter_mm": 3.2, "count": 2, "tol_mm": 0.05}],
        "summaries": _summaries(holes=[(3.0, 2)]),
    })
    assert res.passed is False
    assert res.evidence["failures"][0]["id"] == "m3"


def test_dimension_audit_fails_on_count_mismatch():
    res = dimension_audit({
        "expectations": [{"id": "m3", "feature": "hole",
                          "diameter_mm": 3.2, "count": 4}],
        "summaries": _summaries(holes=[(3.2, 2)]),
    })
    assert res.passed is False
    assert "found 2" in res.evidence["failures"][0]["why"]


def test_dimension_audit_counts_across_parts():
    summaries = {**_summaries(holes=[(3.2, 2)], part="body"),
                 **_summaries(holes=[(3.2, 2)], part="lid")}
    res = dimension_audit({
        "expectations": [{"id": "m3", "feature": "hole",
                          "diameter_mm": 3.2, "count": 4}],
        "summaries": summaries,
    })
    assert res.passed is True


def test_dimension_audit_part_filter():
    summaries = {**_summaries(holes=[(3.2, 2)], part="body"),
                 **_summaries(holes=[(3.2, 2)], part="lid")}
    res = dimension_audit({
        "expectations": [{"id": "m3", "feature": "hole", "part": "lid",
                          "diameter_mm": 3.2, "count": 2}],
        "summaries": summaries,
    })
    assert res.passed is True


def test_dimension_audit_bbox():
    ok = dimension_audit({
        "expectations": [{"id": "size", "feature": "bbox",
                          "bbox_mm": [54.0, 84.0, 14.0], "tol_mm": 0.1}],
        "summaries": {}, "bbox_mm": (54.0, 84.0, 14.05),
    })
    assert ok.passed is True
    bad = dimension_audit({
        "expectations": [{"id": "size", "feature": "bbox",
                          "bbox_mm": [54.0, 84.0, 14.0], "tol_mm": 0.1}],
        "summaries": {}, "bbox_mm": (54.0, 84.0, 16.0),
    })
    assert bad.passed is False


def test_fillet_family_flags_orphan():
    res = fillet_family({
        "family": [1.2, 2.4],
        "summaries": _summaries(fillets=[(1.2, 8), (0.8, 2)]),
    })
    assert res.passed is False
    assert res.severity == "warn"
    assert res.evidence["orphans"] == [
        {"part": "body", "radius_mm": 0.8, "count": 2}
    ]


def test_fillet_family_passes_within_tolerance():
    res = fillet_family({
        "family": [1.2],
        "summaries": _summaries(fillets=[(1.16, 4)]),  # within 0.05 mm
    })
    assert res.passed is True
