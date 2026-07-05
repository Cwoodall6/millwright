"""Deterministic, analytical-only CAD check primitives.

See docs/superpowers/specs/2026-05-15-cad-mock-assembly-design.md for the
full contract. This package exports:

- types: CheckResult, CheckSpec, Step, PrintSpec, MaterialProfile, FitClass, Severity
- defaults: MATERIAL_DEFAULTS
- hashing: hash_material_profile
- static: min_distance, overlap_volume, clearance_shell
- swept: linear_sweep, joint_sweep
- printability: overhang_angles, bridge_spans, show_face_supports
- intent: intent_joints_bound

Public predicate functions take a CheckSpec dict and the resolved
MaterialProfile, and return a CheckResult. Predicates never raise on a
*failure of the model* — they return CheckResult(passed=False). They
*do* raise on a malformed CheckSpec; the runner catches that and turns
it into a harness_error CheckResult.
"""

from agents.cad.checks.types import (
    CheckResult,
    CheckSpec,
    FitClass,
    MaterialProfile,
    PrintSpec,
    Severity,
    Step,
)

__all__ = [
    "CheckResult",
    "CheckSpec",
    "FitClass",
    "MaterialProfile",
    "PrintSpec",
    "Severity",
    "Step",
]
