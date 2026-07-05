"""Intent-vs-geometry checks: dimension audit and fillet-family discipline.

These close the gap where a model passes every physical check but silently
diverges from the declared design intent (a 3.0 mm hole where PARAMS says
3.2, an orphan 0.8 mm fillet outside the declared family).

Both predicates take a pre-resolved CheckSpec dict — the runner loads
`projects/<name>/cad/acceptance.json` and the model's `FILLET_FAMILY`
export, pairs them with the dimensioner's extracted feature summaries,
and dispatches here. The predicates never touch the filesystem.

Spec keys for ``dimension_audit``:
    expectations: list[dict]   — acceptance.json `dimensional` entries:
        {"id", "feature": "hole"|"fillet"|"bbox",
         "diameter_mm"|"radius_mm"|"bbox_mm", "count", "tol_mm", "part"?, "source"?}
    summaries: dict[str, dict] — per part label:
        {"holes":   [{"diameter_mm", "count"}, ...],
         "fillets": [{"radius_mm", "count"}, ...]}
    bbox_mm: tuple[float, float, float] | None — model bounding box.

Spec keys for ``fillet_family``:
    family: list[float]        — declared cosmetic fillet radii.
    summaries: dict[str, dict] — same shape as above.
"""
from __future__ import annotations

from typing import Any

from agents.cad.checks.types import CheckResult

_DEFAULT_TOL_MM = 0.05
_FAMILY_TOL_MM = 0.05


def _iter_summaries(summaries: dict[str, dict], key: str):
    for part, summary in summaries.items():
        for entry in summary.get(key, []):
            yield part, entry


def _audit_one(exp: dict, summaries: dict[str, dict],
               bbox_mm: tuple[float, float, float] | None) -> dict[str, Any]:
    """Evaluate one dimensional expectation. Returns an evidence record."""
    feature = exp.get("feature", "hole")
    tol = float(exp.get("tol_mm", _DEFAULT_TOL_MM))
    part_filter = exp.get("part")
    record: dict[str, Any] = {"id": exp.get("id", "?"), "feature": feature,
                              "expected": {k: v for k, v in exp.items()
                                           if k not in ("id", "feature")}}

    if feature == "bbox":
        want = exp.get("bbox_mm")
        if bbox_mm is None or not isinstance(want, (list, tuple)) or len(want) != 3:
            record["ok"] = False
            record["found"] = list(bbox_mm) if bbox_mm else None
            record["why"] = "bbox expectation malformed or model bbox unavailable"
            return record
        deltas = [abs(float(w) - b) for w, b in zip(want, bbox_mm)]
        record["found"] = [round(b, 3) for b in bbox_mm]
        record["ok"] = all(d <= tol for d in deltas)
        if not record["ok"]:
            record["why"] = f"bbox off by {[round(d, 3) for d in deltas]} mm (tol {tol})"
        return record

    if feature == "hole":
        dim_key, sum_key, sum_dim = "diameter_mm", "holes", "diameter_mm"
    elif feature == "fillet":
        dim_key, sum_key, sum_dim = "radius_mm", "fillets", "radius_mm"
    else:
        record["ok"] = False
        record["why"] = f"unknown feature kind {feature!r}"
        return record

    want_dim = exp.get(dim_key)
    want_count = exp.get("count")
    if want_dim is None:
        record["ok"] = False
        record["why"] = f"expectation missing {dim_key!r}"
        return record

    found = []
    matched_count = 0
    for part, entry in _iter_summaries(summaries, sum_key):
        if part_filter and part != part_filter:
            continue
        found.append({"part": part, **entry})
        if abs(float(entry[sum_dim]) - float(want_dim)) <= tol:
            matched_count += int(entry.get("count", 0))

    record["found"] = found
    if want_count is not None and matched_count != int(want_count):
        record["ok"] = False
        record["why"] = (f"expected {want_count}× {feature} at "
                         f"{want_dim}±{tol} mm, found {matched_count}")
    elif want_count is None and matched_count == 0:
        record["ok"] = False
        record["why"] = f"no {feature} within {tol} mm of {want_dim} mm"
    else:
        record["ok"] = True
    return record


def dimension_audit(spec: dict) -> CheckResult:
    """Compare declared dimensional intent against extracted geometry."""
    expectations = spec.get("expectations") or []
    summaries = spec.get("summaries") or {}
    bbox_mm = spec.get("bbox_mm")

    records = [_audit_one(exp, summaries, bbox_mm) for exp in expectations]
    failures = [r for r in records if not r["ok"]]
    return CheckResult(
        label=spec.get("label", "dimension_audit"),
        kind="dimension_audit",
        severity=spec.get("severity", "blocker"),
        passed=not failures,
        evidence={"n_expectations": len(records),
                  "failures": failures if failures else [],
                  "audited": records},
        threshold=None,
    )


def fillet_family(spec: dict) -> CheckResult:
    """Flag fillet radii that sit outside the declared cosmetic family."""
    family = [float(r) for r in (spec.get("family") or [])]
    summaries = spec.get("summaries") or {}

    orphans = []
    n_fillets = 0
    for part, entry in _iter_summaries(summaries, "fillets"):
        radius = float(entry["radius_mm"])
        n_fillets += int(entry.get("count", 0))
        if not any(abs(radius - f) <= _FAMILY_TOL_MM for f in family):
            orphans.append({"part": part, "radius_mm": radius,
                            "count": entry.get("count")})

    return CheckResult(
        label=spec.get("label", "fillet_family"),
        kind="fillet_family",
        severity=spec.get("severity", "warn"),
        passed=not orphans,
        evidence={"family": family, "n_fillets": n_fillets,
                  "orphans": orphans},
        threshold=None,
    )
