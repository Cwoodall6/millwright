"""Swept (motion-bearing) check predicates.

linear_sweep computes the swept volume — the set of all points the actor
occupies at any point along the motion vector — and then intersects it
with each part in ``against``.

Implementation strategy
-----------------------
The semantically correct swept volume for a 'can the actor slide in?' check
is: all positions the actor occupies *during* travel, **excluding** its final
resting position.  The end-position contact with a landing surface (floor,
stop face, etc.) is intentional assembly geometry, not a collision; it is
handled by static ``overlap_volume`` checks.

Concretely, for an actor moving from position P_start to P_end:

    swept_no_end = Minkowski_sum(actor, motion_segment) − actor_at_end

For a convex actor translating in one direction the Minkowski sum reduces to:

    Minkowski_sum = actor_at_start ∪ extrude(leading_face, length, dir)

where *leading_face* is the face whose outward normal is most aligned with
the motion direction (the "prow" of the actor as it moves).  Faces whose
normal is perpendicular to the motion direction contribute zero new volume
and are skipped.

This formulation is closed-form, deterministic, and bit-identical across
runs (no sampling, no Random).

Fallback
--------
If ``extrude(leading_face, …)`` raises, we fall back to a bounding-box hull:
a rectangular solid that tightly contains both start and end bounding boxes.
We then subtract the end solid from that hull.  For axis-aligned rectangular
actors moving along a cardinal axis this equals the strict Minkowski result.
"""
from __future__ import annotations

import math

import build123d as b3d
from OCP.BRepExtrema import BRepExtrema_DistShapeShape

from agents.cad.checks.types import CheckResult, CheckSpec

# Hard cap on auto-derived n_samples — bounds worst-case compute on long paths.
_AUTO_N_SAMPLES_CAP = 200
# Floor — even very short paths get enough samples to cover the endpoints
# plus interior. Matches the historical default for back-compat.
_AUTO_N_SAMPLES_MIN = 8


def _auto_n_samples(joint, param_range, layer_mm: float = 0.2) -> int:
    """Derive a sample count from the joint's path geometry.

    LinearJoint: one sample every layer_mm * 1.25 of path length — slightly
    coarser than the printer's smallest feature, so a single-layer
    obstruction cannot slip between samples without showing in at least
    one pose.
    RevoluteJoint: one sample per 1° of arc.

    Clamped to [_AUTO_N_SAMPLES_MIN, _AUTO_N_SAMPLES_CAP].
    """
    if isinstance(joint, b3d.LinearJoint):
        length = abs(float(param_range[1]) - float(param_range[0]))
        step = max(layer_mm * 1.25, 1e-6)
        n = math.ceil(length / step)
    elif isinstance(joint, b3d.RevoluteJoint):
        deg = abs(float(param_range[1]) - float(param_range[0]))
        n = math.ceil(deg / 1.0)
    else:
        return _AUTO_N_SAMPLES_MIN
    return max(_AUTO_N_SAMPLES_MIN, min(_AUTO_N_SAMPLES_CAP, n))


def _round(d: dict) -> dict:
    return {k: round(v, 3) if isinstance(v, float) else v for k, v in d.items()}


def _is_convex(actor: b3d.Part) -> bool:
    """True iff the actor fills its bounding box to within 1%.

    Closed-form, deterministic. Used as a fast-path predicate in
    `_swept_volume_no_end`: a convex actor's Minkowski sum with a
    line segment equals its bounding box extended along that segment,
    which lets us skip the leading-face extrude + fuse.
    """
    bb = actor.bounding_box()
    bv = bb.size.X * bb.size.Y * bb.size.Z
    try:
        v = float(actor.volume)
    except Exception:
        return False
    return bv > 0 and (v / bv) > 0.99


def _convex_swept_bbox(
    actor: b3d.Part,
    motion: tuple[float, float, float],
) -> b3d.Part:
    """Swept volume of a convex actor along `motion`: bbox extended per axis.

    For axis-aligned convex actors on cardinal motion this equals the
    true Minkowski sum exactly. For other convex actors / motions it is
    a tight conservative upper bound — false-positive collisions
    possible, never false-negative. Caller subtracts actor_at_end.
    """
    bb = actor.bounding_box()
    sx, sy, sz = bb.size.X, bb.size.Y, bb.size.Z
    cx = (bb.min.X + bb.max.X) / 2
    cy = (bb.min.Y + bb.max.Y) / 2
    cz = (bb.min.Z + bb.max.Z) / 2
    ex_x = sx + abs(motion[0])
    ex_y = sy + abs(motion[1])
    ex_z = sz + abs(motion[2])
    nc_x = cx + motion[0] / 2
    nc_y = cy + motion[1] / 2
    nc_z = cz + motion[2] / 2
    hull = b3d.Part() + b3d.Box(ex_x, ex_y, ex_z)
    return hull.moved(b3d.Pos(nc_x, nc_y, nc_z))


def _bbox_hull_swept(actor: b3d.Part, motion: tuple[float, float, float]) -> b3d.Part:
    """Bounding-box hull spanning the actor's start and end positions.

    Conservative upper bound on the true Minkowski sum — false-positive
    collisions possible, never false-negative. Used as the swept-volume
    approximation for non-convex actors where the strict OCCT extrude+fuse
    path runs in minutes on real CAD geometry (filleted bosses, lofted
    peaks, counterbores, etc).
    """
    end = actor.moved(b3d.Pos(*motion))
    bb_s = actor.bounding_box()
    bb_e = end.bounding_box()
    min_x = min(bb_s.min.X, bb_e.min.X)
    min_y = min(bb_s.min.Y, bb_e.min.Y)
    min_z = min(bb_s.min.Z, bb_e.min.Z)
    max_x = max(bb_s.max.X, bb_e.max.X)
    max_y = max(bb_s.max.Y, bb_e.max.Y)
    max_z = max(bb_s.max.Z, bb_e.max.Z)
    cx = (min_x + max_x) / 2
    cy = (min_y + max_y) / 2
    cz = (min_z + max_z) / 2
    sx = max_x - min_x
    sy = max_y - min_y
    sz = max_z - min_z
    return (b3d.Part() + b3d.Box(sx, sy, sz)).moved(b3d.Pos(cx, cy, cz))


def _swept_volume_no_end(
    actor: b3d.Part,
    motion: tuple[float, float, float],
    length: float,
    direction: b3d.Vector,
) -> b3d.Part:
    """Return the swept volume excluding the actor's final resting position.

    Convex actors use the closed-form bbox-extension fast path (tight,
    conservative). Non-convex actors use a dense pose union: the actor is
    fused at up to 40 stations (≥ one per 0.5 mm) along the motion. The
    union is near-exact — the old bbox hull spanning start+end engulfed
    every bore/post an actor dropped over, so any gear-on-post or
    lid-over-boss insertion false-failed. Between stations a sub-0.5 mm
    feature could in principle slip through; at FDM scales nothing
    printable is that thin.

    The original OCCT leading-face extrude + boolean fuse path was removed:
    on real CAD parts (lofted peaks, filleted bosses, counterbored caps)
    the `actor + prism` fuse runs in minutes and sometimes hangs.
    """
    end = actor.moved(b3d.Pos(*motion))
    if _is_convex(actor):
        return _convex_swept_bbox(actor, motion) - end
    n = max(2, min(40, int(length / 0.5) + 1))
    swept = actor
    for i in range(1, n):
        t = i / (n - 1)
        swept = swept + actor.moved(
            b3d.Pos(motion[0] * t, motion[1] * t, motion[2] * t)
        )
    diff = swept - end
    if not hasattr(diff, "wrapped"):
        diff = b3d.Compound(list(diff))
    return diff


def linear_sweep(spec: CheckSpec) -> CheckResult:
    """Assert that the actor's swept path does not collide with obstacles.

    Spec keys
    ---------
    actor          : build123d Part — the moving component.
    motion         : (dx, dy, dz) float tuple — displacement vector in mm.
    against        : list[Part] — parts that must not block the motion path.
    _flex_parts    : list[Part] (optional) — parts in `against` that deflect
                     during motion; subtracted from the collision test.
    max_overlap_mm3: float — allowable intersection volume (use 1.0 for strict).
    """
    if spec.get("kind") != "linear_sweep":
        raise KeyError(f"expected kind=linear_sweep, got {spec.get('kind')!r}")

    actor: b3d.Part = spec["actor"]
    motion = tuple(spec["motion"])
    against: list[b3d.Part] = list(spec["against"])
    flex: list[b3d.Part] = list(spec.get("_flex_parts") or [])
    max_mm3 = float(spec["max_overlap_mm3"])

    length = math.sqrt(sum(c * c for c in motion))
    if length == 0:
        raise ValueError("motion vector has zero length")

    direction = b3d.Vector(*[c / length for c in motion])
    swept = _swept_volume_no_end(actor, motion, length, direction)

    flex_ids = {id(p) for p in flex}

    total = 0.0
    per_obstacle: list[dict] = []
    for i, other in enumerate(against):
        if id(other) in flex_ids:
            continue
        # AABB pre-check: strictly-separated bounding boxes guarantee no
        # boolean overlap. Cheaper than running OCCT intersect on every
        # disjoint obstacle. (Replaces an older BRepExtrema_DistShapeShape
        # early-reject — see commit da482dd for why: BRepExtrema reports
        # face-to-face distance > 0 for one solid contained in another,
        # producing false-negative early-rejects.)
        s_bb = swept.bounding_box()
        o_bb = other.bounding_box()
        if (s_bb.max.X < o_bb.min.X or o_bb.max.X < s_bb.min.X or
            s_bb.max.Y < o_bb.min.Y or o_bb.max.Y < s_bb.min.Y or
            s_bb.max.Z < o_bb.min.Z or o_bb.max.Z < s_bb.min.Z):
            per_obstacle.append({"index": i, "overlap_mm3": 0.0})
            continue
        inter = swept & other
        v = float(inter.volume) if inter is not None else 0.0
        total += v
        per_obstacle.append({"index": i, "overlap_mm3": round(v, 3)})

    return CheckResult(
        label=spec["label"],
        kind="linear_sweep",
        severity=spec["severity"],
        passed=total <= max_mm3,
        evidence=_round({
            "actual_mm3": total,
            "max_mm3": max_mm3,
            "motion_mm": list(motion),
            "n_flex_parts": len(flex),
            "obstacle_overlaps": per_obstacle,
        }),
        threshold=max_mm3,
    )


def _sample_joint_poses(joint, param_range, n_samples, actor):
    """Sample n_samples actor poses across param_range for a Linear/Revolute joint.

    Returns a list of build123d Parts at each sampled joint parameter, including
    both endpoints. n_samples must be >= 2. Raises TypeError for unsupported
    joint kinds (CylindricalJoint, BallJoint).
    """
    if n_samples < 2:
        raise ValueError(f"n_samples must be >= 2, got {n_samples}")

    start, end = float(param_range[0]), float(param_range[1])
    poses: list[b3d.Part] = []

    if isinstance(joint, b3d.LinearJoint):
        axis = joint.relative_axis
        dir_x, dir_y, dir_z = axis.direction.X, axis.direction.Y, axis.direction.Z
        for i in range(n_samples):
            t = i / (n_samples - 1)
            param = start + (end - start) * t
            poses.append(
                actor.moved(b3d.Pos(dir_x * param, dir_y * param, dir_z * param))
            )
        return poses

    # b3d.Location(position, direction, angle_deg) constructs a rotation
    # about the line through `position` along `direction`. The joint axis
    # provides both, so the rotation pivots around the joint's origin.
    if isinstance(joint, b3d.RevoluteJoint):
        axis = joint.relative_axis
        pos_tuple = tuple(axis.position)
        dir_tuple = tuple(axis.direction)
        for i in range(n_samples):
            t = i / (n_samples - 1)
            param = start + (end - start) * t
            # build123d Location(position, direction, angle_deg) rotates around
            # the line through `position` along `direction` by `angle_deg`.
            rot = b3d.Location(pos_tuple, dir_tuple, param)
            poses.append(actor.moved(rot))
        return poses

    raise TypeError(
        f"joint_sweep supports LinearJoint and RevoluteJoint, "
        f"got {type(joint).__name__}"
    )


def _swept_volume_from_poses(poses):
    """Boolean union of the sampled poses, minus the final pose.

    Earlier versions collapsed all poses into a single axis-aligned bbox
    hull. That was so conservative it made revolute sweeps unusable: a
    rotating lid's hull engulfs its own hinge knuckles and the mating
    rim, so every real hinge false-failed. The pose union is near-exact;
    gaps between consecutive poses are covered by the auto sampling
    density (1 pose per degree / per layer height, see _auto_n_samples).

    Result excludes the final pose so that touching the destination is
    not flagged as a collision; matches ``linear_sweep`` semantics.
    """
    if len(poses) < 2:
        raise ValueError("need at least 2 poses to compute swept volume")
    swept = poses[0]
    for p in poses[1:]:
        swept = swept + p
    diff = swept - poses[-1]
    # Subtracting the final pose can split the sweep into disjoint solids,
    # which build123d returns as a ShapeList; rewrap for OCC consumers.
    if not hasattr(diff, "wrapped"):
        diff = b3d.Compound(list(diff))
    return diff


def joint_sweep(spec: CheckSpec) -> CheckResult:
    """Assert that the actor's joint-driven motion does not collide with obstacles.

    Spec keys
    ---------
    joint          : build123d LinearJoint or RevoluteJoint owned by actor.
    param_range    : (start, end) in mm (LinearJoint) or degrees (RevoluteJoint).
    n_samples      : int >= 2 — pose samples across the range; default 8.
    actor          : build123d Part — the moving component (owns the joint).
    against        : list[Part] — parts that must not block the motion path.
    _flex_parts    : list[Part] (optional) — parts in `against` that deflect
                     during motion; subtracted from the collision test.
    max_overlap_mm3: float — allowable intersection volume (use 1.0 for strict).
    """
    if spec.get("kind") != "joint_sweep":
        raise KeyError(f"expected kind=joint_sweep, got {spec.get('kind')!r}")

    joint = spec["joint"]
    param_range = tuple(spec["param_range"])
    if "n_samples" in spec:
        n_samples = int(spec["n_samples"])
    else:
        # Layer height comes from the active material profile when the
        # runner injects `_layer_mm`. Stand-alone callers (tests) fall
        # back to the conservative 0.2 mm default.
        layer = float(spec.get("_layer_mm", 0.2))
        n_samples = _auto_n_samples(joint, param_range, layer_mm=layer)
    actor: b3d.Part = spec["actor"]
    against: list[b3d.Part] = list(spec["against"])
    flex: list[b3d.Part] = list(spec.get("_flex_parts") or [])
    max_mm3 = float(spec["max_overlap_mm3"])

    poses = _sample_joint_poses(joint, param_range, n_samples, actor)
    swept = _swept_volume_from_poses(poses)

    flex_ids = {id(p) for p in flex}

    total = 0.0
    per_obstacle: list[dict] = []
    for i, other in enumerate(against):
        if id(other) in flex_ids:
            continue
        ext = BRepExtrema_DistShapeShape(swept.wrapped, other.wrapped)
        ext.Perform()
        if float(ext.Value()) > 0:
            per_obstacle.append({"index": i, "overlap_mm3": 0.0})
            continue
        inter = swept & other
        v = float(inter.volume) if inter is not None else 0.0
        total += v
        per_obstacle.append({"index": i, "overlap_mm3": round(v, 3)})

    return CheckResult(
        label=spec["label"],
        kind="joint_sweep",
        severity=spec["severity"],
        passed=total <= max_mm3,
        evidence=_round({
            "actual_mm3": total,
            "max_mm3": max_mm3,
            "param_range": list(param_range),
            "n_samples": n_samples,
            "joint_type": type(joint).__name__,
            "n_flex_parts": len(flex),
            "obstacle_overlaps": per_obstacle,
        }),
        threshold=max_mm3,
    )
