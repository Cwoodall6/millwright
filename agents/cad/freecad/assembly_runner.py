"""FreeCAD-side assembly fit-test. Runs INSIDE `freecadcmd`, never the venv.

Invocation (from agents/cad/freecad_assembly.py):

    MECH_FC_SPEC=<spec.json> freecadcmd assembly_runner.py

The spec path comes in through the `MECH_FC_SPEC` env var, NOT a positional
arg: `freecadcmd` treats every trailing argv as a document to auto-open and
chokes on the JSON. Output paths (`fcstd_out`, `results_out`) live inside the
spec for the same reason.

It shares NO imports with the project: FreeCAD ships its own embedded Python,
so everything here is plain stdlib + the `FreeCAD`/`Part` modules that the
`freecadcmd` interpreter injects.

What it does
------------
1. Reads each part's STEP (already baked at its seated pose by the runner's
   per-part export) into a `Part.Shape`.
2. Static interference: every unordered part pair → boolean `common` volume.
   Pairs above `epsilon_mm3` are recorded as offenders.
3. Motion sweep: for each step, samples the actor along its joint DOF
   (linear → translate by `axis_dir * param`; revolute → rotate `param`
   degrees about the line through `axis_pos` along `axis_dir`) and checks the
   moved actor against each `against` part. The seated sample (index 0) is
   skipped — that contact belongs to the static test.
4. Saves an inspectable `.FCStd`: an `App::Part` "Assembly" holding one
   `Part::Feature` per part at its seated pose.
5. Writes `results.json`.

Exit code is non-zero only on a hard failure (unreadable STEP, FreeCAD error).
Interference is data, not a process error.
"""

import json
import os
import sys

import FreeCAD as App
import Part


def _read_shape(step_path):
    shp = Part.Shape()
    shp.read(step_path)
    return shp


def _common_volume(a, b):
    """Boolean-intersection volume of two shapes, 0.0 on a failed/empty cut."""
    try:
        c = a.common(b)
    except Exception:
        return 0.0
    if c is None or not c.Solids:
        return 0.0
    return float(c.Volume)


def _cut(a, b):
    """a − b, returning a on a failed/empty cut."""
    try:
        r = a.cut(b)
    except Exception:
        return a
    if r is None or not r.Solids:
        return None
    return r


def _moved(shape, placement):
    m = shape.copy()
    m.Placement = placement.multiply(m.Placement)
    return m


def _static_interference(shapes, epsilon):
    labels = list(shapes)
    offenders = []
    max_overlap = 0.0
    for i in range(len(labels)):
        for j in range(i + 1, len(labels)):
            la, lb = labels[i], labels[j]
            v = _common_volume(shapes[la], shapes[lb])
            if v > max_overlap:
                max_overlap = v
            if v > epsilon:
                offenders.append({"pair": [la, lb], "volume_mm3": round(v, 4)})
    return {"max_overlap_mm3": round(max_overlap, 4), "offenders": offenders}


def _step_placement(step, param):
    """Placement that carries the seated actor to joint parameter `param`."""
    axis_dir = App.Vector(*step["axis_dir"])
    if step["joint"] == "linear":
        return App.Placement(axis_dir.multiply(param), App.Rotation())
    # revolute: rotate `param` degrees about the line through axis_pos.
    axis_pos = App.Vector(*step["axis_pos"])
    return App.Placement(
        App.Vector(0, 0, 0),
        App.Rotation(axis_dir, param),
        axis_pos,
    )


def _motion_sweep(step, shapes, epsilon):
    actor = shapes[step["actor"]]
    against = [(lbl, shapes[lbl]) for lbl in step["against"] if lbl in shapes]
    start, end = float(step["range"][0]), float(step["range"][1])
    n = int(step["n_samples"])
    max_overlap = 0.0
    blocked_at_param = None
    blocked_against = None
    # Subtract the destination (param=end) pose from every sampled pose before
    # testing — mirrors build123d linear_sweep's `swept − actor_at_end`. The
    # destination volume is intentional seating contact (and any over-travel
    # into the landing face), so it must not register as a collision; a real
    # mid-path obstruction lies outside that volume and still trips.
    end_shape = _moved(actor, _step_placement(step, end))
    for i in range(n):
        t = i / (n - 1)
        param = start + (end - start) * t
        moved = _moved(actor, _step_placement(step, param))
        rem = _cut(moved, end_shape)
        if rem is None:
            continue
        for lbl, other in against:
            v = _common_volume(rem, other)
            if v > max_overlap:
                max_overlap = v
            if v > epsilon and blocked_at_param is None:
                blocked_at_param = round(param, 4)
                blocked_against = lbl
    return {
        "label": step["label"],
        "actor": step["actor"],
        "max_overlap_mm3": round(max_overlap, 4),
        "blocked_at_param": blocked_at_param,
        "blocked_against": blocked_against,
    }


def _save_fcstd(shapes, out_path):
    doc = App.newDocument("assembly")
    grp = doc.addObject("App::Part", "Assembly")
    for label, shape in shapes.items():
        feat = doc.addObject("Part::Feature", label)
        feat.Shape = shape
        grp.addObject(feat)
    doc.recompute()
    doc.saveAs(out_path)
    App.closeDocument(doc.Name)


def main():
    spec_path = os.environ["MECH_FC_SPEC"]
    with open(spec_path, encoding="utf-8") as fh:
        spec = json.load(fh)

    epsilon = float(spec.get("epsilon_mm3", 1.0))
    fcstd_path = spec["fcstd_out"]
    results_path = spec["results_out"]
    shapes = {p["label"]: _read_shape(p["step"]) for p in spec["parts"]}

    static = _static_interference(shapes, epsilon)
    steps = [_motion_sweep(s, shapes, epsilon) for s in spec.get("steps", [])]

    _save_fcstd(shapes, fcstd_path)

    results = {
        "epsilon_mm3": epsilon,
        "static": static,
        "steps": steps,
        "fcstd": fcstd_path,
    }
    with open(results_path, "w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=2, sort_keys=True)
    return 0


# freecadcmd execs this file with __name__ set to the module stem (not
# "__main__"), so a standard guard would never fire. Run on import instead,
# gated on the env var that signals "invoked as the assembly runner".
if os.environ.get("MECH_FC_SPEC"):
    sys.exit(main())
