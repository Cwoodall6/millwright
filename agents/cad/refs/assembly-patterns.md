# Assembly Patterns

Common mechanical patterns for FDM-printed assemblies. Each entry has dimensions, a sketch (text), and rules-of-thumb.

## Snap-fit cantilever

A finger that flexes once during assembly and locks in place. Sized so the bend stress is below the material's yield, and the lock face is undercut so it can't pop loose without re-flexing.

```
        snap face (undercut 30°)
              ↘
              ┌──┐
       ━━━━━━━┛  ┃  ← lock height: 1.0 – 1.5 mm
              ↑  ┃
       cantilever (length L)
              ┃
       ━━━━━━━┛
```

**Sizing for PLA:**
- Cantilever **length L** ≥ 12 × thickness for one-shot snap; ≥ 18 × thickness for repeated cycles.
- Cantilever **thickness** = 1.6 – 2.4 mm (multiple of nozzle width).
- Lock height: 1.0 mm (light retention) to 1.5 mm (firm retention). Sharper than this risks shearing on insertion.
- Insertion ramp: 30°. Removal undercut: 0° (one-time) to 30° (repeated).

**Print orientation:** lay the cantilever along a layer line so it bends across grain, not with it. Cantilevers oriented with their length parallel to Z snap off at a layer line.

## Captive nut pocket

A hex pocket on the back side of a wall, sized just oversize so the nut drops in but can't rotate. Used when through-bolting from the show face.

| Nut | Across-flats (a/f) | Pocket dim | Pocket depth |
|-----|--------------------|------------|--------------|
| M2  | 4.0 mm             | 4.2 hex    | 1.8 mm       |
| M2.5| 5.0                | 5.2 hex    | 2.2          |
| M3  | 5.5                | 5.7 hex    | 2.6          |
| M4  | 7.0                | 7.2 hex    | 3.4          |

**Rules:**
- Pocket dim = a/f + 0.2 mm slip clearance.
- Pocket depth = nut height + 0.2 mm so the nut sits flush.
- The nut must be loaded **into** the pocket from a face the print can deposit onto cleanly — usually from the back of the wall, with the pocket opening facing up at print time. Don't put captive-nut pockets on overhanging walls.

## Threaded (heatset) insert

Brass insert melted into a boss. Industry standard is **Ruthex** (or interchangeable Voxel/Triangle) sizes.

| Thread | Insert OD (lead-in) | Insert OD (full) | Insert length | Pocket Ø (lead-in) | Pocket Ø (full) | Pocket depth |
|--------|---------------------|------------------|---------------|--------------------|-----------------| -------------|
| M2     | 3.2                 | 3.6              | 4.0           | 3.2                | 3.4             | 4.2          |
| M2.5   | 4.0                 | 4.6              | 5.7           | 4.0                | 4.2             | 5.9          |
| M3     | 4.0                 | 4.6              | 5.7           | 4.0                | 4.2             | 5.9          |
| M4     | 5.6                 | 6.4              | 8.1           | 5.6                | 5.8             | 8.3          |

**Install procedure:**
1. Boss OD ≥ insert OD + 1.5 mm wall on each side (= insert OD + 3 mm).
2. Set soldering iron to 200 °C with a flat-tip or insert-specific bit.
3. Place insert in pocket lead-in; press straight down with the iron.
4. Insert melts in until flush; remove iron immediately. Don't overheat — plastic boss can collapse.

**Print orientation:** insert axis = print Z axis. Don't put insert pockets in walls where the pocket would open sideways at print time.

## Boss + screw — standard combos

| Screw | Boss OD | Pilot Ø (self-tap) | Through-Ø (clearance) |
|-------|---------|--------------------|-----------------------|
| M2    | 5.6     | 1.6                | 2.2                   |
| M2.5  | 6.5     | 2.05               | 2.7                   |
| M3    | 8.0     | 2.5                | 3.2                   |
| M4    | 10.0    | 3.3                | 4.3                   |

**Add stiffening ribs** for any boss > 10 mm tall. Two ribs at 90° is enough; the rib should be ≥ wall thickness and at least 60% of the boss height.

## Living hinge

A thin web that bends millions of times without fatigue. PLA does not do this — it cracks. PETG and PP work; PA is best.

- **PLA:** don't. Use a pin hinge (separate parts) instead.
- **PETG:** thickness 0.4 – 0.6 mm, length ≥ 4 mm, bend radius ≥ 2 mm.
- **PA:** thickness 0.4 – 0.8 mm, length ≥ 3 mm, bend radius ≥ 1 mm.

Hinge axis must run **with** layer lines, not across — otherwise it splits at the first bend.

## Joint-based positioning

build123d ships five `Joint` types. Each joint is a named coordinate frame on a part plus a constraint rule. Use them instead of hand-rolling `Pos`/`Rot` math — joint locations follow the part when geometry changes, raw transforms don't.

| Joint | Degrees of freedom | Use |
|-------|--------------------|-----|
| `RigidJoint` | 0 | Bolted, glued, snap-fit — anything stationary |
| `RevoluteJoint` | 1 (rotation) | Hinges, knobs, motor shafts |
| `LinearJoint` | 1 (translation) | Sliders, drawers, plungers |
| `CylindricalJoint` | 2 (rot + trans) | Screws-in-thread, rotary plus axial |
| `BallJoint` | 3 (rotation) | Sockets, gimbals |

### Pattern: rigid mate

```python
from build123d import Part, Box, RigidJoint, Plane, Pos

case = Box(80, 50, 30)
RigidJoint("lid_seat", to_part=case, joint_location=Plane.XY * Pos(0, 0, 30))

lid = Box(80, 50, 4)
RigidJoint("body", to_part=lid, joint_location=Plane.XY)

case.joints["lid_seat"].connect_to(lid.joints["body"])
# lid is now positioned with its "body" frame coincident with case's "lid_seat" frame
```

### Pattern: revolute hinge

```python
from build123d import RevoluteJoint, Axis

door = Box(40, 4, 30)
RevoluteJoint(
    label="hinge",
    to_part=door,
    axis=Axis.Z,
    angular_range=(0, 180),
)

frame_door_axis = Plane.XY * Pos(-20, 0, 0)
RigidJoint("hinge_anchor", to_part=frame, joint_location=frame_door_axis)

frame.joints["hinge_anchor"].connect_to(door.joints["hinge"], angle=90)
```

### Rules

- **Name joints semantically:** `lid_seat`, `pcb_mount_0`, `hinge_anchor`. Avoid index-based names.
- **One joint per mating feature.** Reusing a joint for two mates is a code smell — make two named joints.
- **Both halves of a mate must own a joint.** `connect_to` matches frames by joint object, not name string.
- **`RevoluteJoint` / `LinearJoint` accept a parameter** at `connect_to(other, angle=...)` or `connect_to(other, position=...)` to pose the mated part at a specific joint state.
- **Joint locations survive part edits** because they're tied to the part's frame, not absolute coords. Refactor existing `Pos`/`Rot` mating code to joints when geometry shifts.

### When to skip joints

One-shot scripts with two or three parts and no expected future edits — a raw `Pos(...)` translation is faster to write. Anything beyond that, use joints.

### Joint-driven assembly testing

Pair a joint with a `joint_sweep` check to verify that a part can slide or rotate through its motion range without collision:

```python
from agents.cad.checks.types import Step

def assembly_steps():
    return [
        Step(
            label="lid_slides_on",
            actor=lid,
            motion=(0, 0, 0),   # ignored when joint is set; kept for back-compat
            against=[case],
            checks=[{
                "kind": "joint_sweep",
                "label": "lid_slide_clear",
                "severity": "blocker",
                "joint": case.joints["lid_seat"],
                "param_range": (0, 30),   # 0..30 mm of LinearJoint travel
                "n_samples": 8,
                "max_overlap_mm3": 1.0,
            }],
        ),
    ]
```

For `RevoluteJoint`, `param_range` is in degrees; the predicate samples poses around the joint axis.

## Decision matrix — self-tap vs heatset vs through-hole

| Concern | Self-tap | Heatset insert | Through-hole + nut |
|---------|----------|----------------|---------------------|
| Disassembly cycles | ≤ 20 | 1000+ | 1000+ |
| Torque tolerance | low | medium | high |
| Wall thickness needed | thin (≥ 3 × screw Ø) | medium (boss = screw Ø + 3 mm) | any |
| Tool for assembly | screwdriver | soldering iron + screwdriver | wrench + screwdriver |
| Cost | $0 | ~$0.05/insert | ~$0.02/nut |
| Failure mode | strips plastic | boss may pop out under abuse | none — all metal |
