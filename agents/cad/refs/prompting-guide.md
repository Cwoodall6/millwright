# CAD Prompting Guide

Use this guide when turning a natural-language CAD request into a build123d model brief. Its job is to prevent the common failure where a valid model is not the requested object. It is written for high-consequence mechanical work, including prototypes that may resemble medical, aerospace, robotics, or safety-critical hardware. It does not certify a design. It helps the CAD agent capture intent, assumptions, tolerances, interfaces, and verification criteria before geometry is authored.

## Core rule

Before writing `model.py`, classify every noun in the prompt.

| Classification | Meaning | Model behavior |
|---|---|---|
| `printed_part` | A part the CAD agent should export for manufacture | Must become a labeled part in `assemble()` |
| `reference_geometry` | Context needed for fit, clearance, envelope, spacing, or visualization | May be modeled as transparent/non-exported construction geometry, or only as PARAMS/acceptance criteria |
| `off_the_shelf_component` | Purchased item such as bearing, screw, motor, PCB, sensor, spring, O-ring, insert | Model simplified keepout/envelope unless exact CAD is available |
| `stock_material` | Wood, sheet metal, extrusion, tubing, fabric, foam, adhesive, gasket sheet | Usually reference geometry or manufacturing assumption, not a printed part |
| `tooling_fixture` | Assembly jig, drill guide, clamp, mask, mold, print support, calibration block | Model only if the user asked for the fixture |
| `manufacturing_process` | FDM, SLA, SLS, CNC, laser cutting, casting, sheet-metal bending | Drives constraints, not a part |
| `environment` | Heat, water, vibration, impact, sterilization, outdoor UV, vacuum, dust, human contact | Drives material, sealing, service, and safety requirements |

If classification changes geometry, ask a clarifying question. Example: “0.5 in wood” can mean a test coupon, a real stock material, a thickness constraint, or a mating surface. Do not silently turn it into a printed block.

## Minimum intent contract

Every non-trivial CAD task needs this contract before modeling:

```markdown
## Intent contract

### Printed parts
| name | role | mates_to | exported? | notes |
|---|---|---|---:|---|
| male_rod | externally threaded half | female_receiver, wood_reference | yes | lower half threaded, upper half smooth |
| female_receiver | internally threaded mating half | male_rod | yes | round part, not a wood block |

### Not printed
| name | classification | role | how represented |
|---|---|---|---|
| wood_panel | reference_geometry / stock_material | 0.5 in thickness constraint | PARAMS only, optional transparent assembly reference, no STL export |

### Interfaces
| id | parts | type | nominal | fit/tolerance | verification |
|---|---|---|---|---|---|
| rod_thread | male_rod to female_receiver | printed_thread | 1 in major, 4 mm pitch | clearance by material profile | overlap + visual thread engagement |

### Acceptance
- Exports contain `male_rod` and `female_receiver`.
- Exports do not contain `wood_receiver`, `wood_block`, or `test_coupon` unless explicitly requested.
- Assembly render shows the male thread passing through a 0.5 in reference gap and engaging the female receiver.
```

Do not proceed when `printed_parts` or `not_printed` are ambiguous.

## Prompt anatomy for users

A strong CAD prompt answers these questions in this order. Users rarely know all terms, so the CAD agent should translate plain language into this structure.

1. **Purpose** - What is the object for? Prototype, load-bearing part, ergonomic handle, enclosure, fixture, demonstration model.
2. **Printed parts** - Which pieces should be manufactured? Use plain labels if needed: “the cap”, “the slider”, “the bracket”.
3. **Things not to print** - What is only context? Wood, human hand, wall, PCB, motor, bearing, screw, cable, shelf, mating product.
4. **Critical interfaces** - What touches, slides, screws, snaps, rotates, seals, clamps, or locates against what?
5. **Motion** - What moves, how far, around what axis, and what must not collide?
6. **Loads and risks** - Pull, shear, torque, bending, impact, vibration, fatigue, heat, fluid, human safety.
7. **Manufacturing process** - FDM, SLA, SLS, CNC, sheet metal, laser cut, unknown. If unknown, ask or pick a default and record it.
8. **Material** - PLA, PETG, ABS, PA/nylon, resin family, aluminum, steel, wood, silicone, TPU, unknown.
9. **Tolerance philosophy** - Loose/easy fit, snug slip fit, press fit, snap fit, sealed fit, cosmetic gap.
10. **Service** - One-time assembly, frequent opening, field repair, sterilization, replacement, inspection.
11. **Aesthetic intent** - Hidden utility part, industrial, friendly product, medical clean, aerospace lightened, soft consumer, showpiece.
12. **Acceptance criteria** - What must be true in renders and dimensions for the user to say “yes”.

## Clarifying-question triggers

Ask before modeling when any of these are true:

- A noun could be either a printed part or reference geometry.
- The user says “through”, “onto”, “into”, “between”, “around”, or “against” without naming both sides of the interface.
- The request includes threads, gears, hinges, snaps, press fits, sliding fits, bearings, seals, springs, or latches.
- The design has two or more printed parts.
- The design touches a human body, medical device, aircraft/drone, vehicle, power tool, high voltage, pressure vessel, food, children’s product, or load-bearing mount.
- The material is unknown and tolerances matter.
- The user asks for “tight”, “smooth”, “waterproof”, “strong”, “lightweight”, “durable”, “safe”, or “medical/aerospace grade”. These are requirements, not dimensions.
- The user references stock material such as wood, sheet metal, acrylic, extrusion, pipe, tubing, foam, fabric, or glass.
- A purchased component is named but its exact model or dimensions are absent.
- A visual form matters but show faces, seams, and fastener visibility are unknown.

Ask one question at a time. Prefer multiple choice. Record the answer in `guidelines.md` and `investigation.json.questions`.

## Standard primitives first

Before modeling functional gears, bearings, threads, shaft keys, pipe/flange systems, fasteners, or their holes, read `agents/cad/refs/mechanical-primitives.md`. If it names a build123d or bd_warehouse helper for the requested feature, use that helper by default. If the helper is not suitable, record a waiver in `investigation.json.standard_primitives` before geometry.

Do not hand-model a functional spur gear as decorative trapezoid teeth, a bearing as a guessed torus, or a screw hole from memory when the standard primitive exists. Decorative simplifications are allowed only when the acceptance criteria also say the feature is decorative and nonfunctional.


## Good prompting patterns

### Explicit part-vs-context prompt

```text
Design a two-piece threaded prototype. Do not model the wood as a printable part. The 0.5 in wood is only a reference thickness.

Printed part 1: male_rod, 1 in OD, 2.5 in long, lower half externally threaded, upper half smooth.
Printed part 2: female_receiver, round/cylindrical, internally threaded to match male_rod.
Reference only: wood_panel, 0.5 in thick, represented only as a spacing constraint or transparent assembly reference.

Acceptance: exported parts are only male_rod and female_receiver. No wood block, no wood_receiver, no rectangular test coupon.
```

### High-consequence prompt

```text
This is an early non-clinical prototype for a hand-held medical-adjacent instrument mount. Do not claim it is safe or certified. Design for bench testing only.

Capture risks before modeling: pinch points, cleanability, gloved use, repeated disassembly, resin/FDM material limits, sharp edges, and failure modes. Ask before choosing material or tolerances.
```

### Complex assembly prompt

```text
Build a four-part printed assembly: base, sliding carriage, hinged latch, and removable cover. Include purchased references: two M3 socket screws, one 608 bearing, and a 6 mm steel shaft. Screws and bearing are not printed. The carriage must slide 40 mm without colliding. The latch must rotate 90 degrees and snap closed. Use PETG FDM, 0.4 mm nozzle, 0.2 mm layer height. Add acceptance criteria for part labels, assembly motion, clearances, screw holes, bearing pocket, latch snap, and no-support print orientation.
```

## Bad prompting patterns and fixes

| Ambiguous prompt | Why it fails | Better prompt |
|---|---|---|
| “Make a threaded rod that goes through wood.” | Wood may become a modeled block or be ignored. | “Wood is reference only, 0.5 in thick. Export a male rod and a separate female receiver.” |
| “Make it fit tight.” | Tight could mean press, transition, snap, or cosmetic gap. | “Use a snug slip fit: part inserts by hand, no tool, no wobble. PETG default slide clearance unless you recommend otherwise.” |
| “Add screws.” | Screw type, access, head, service life, and holes unknown. | “Use 4x M3 socket-head screws, through-clearance in lid, heat-set inserts in base, hidden from show face.” |
| “Make a gear train.” | Module, tooth count, backlash, shafting, gear ratio unknown. | “Two spur gears, module 1.0, 20:40 teeth, 0.2 mm backlash, 5 mm shafts, print flat, verify mesh clearance.” |
| “Make a snap lid.” | Snap type, cycle count, material, removal path unknown. | “PETG cantilever snaps, openable 100 cycles, finger-removable, tabs are flex parts in assembly checks.” |
| “Medical grade.” | Certification and material compliance are not CAD geometry. | “Prototype only. Use smooth cleanable geometry, 2 mm fillets, no crevices, no certification claim.” |

## Mechanical topics checklist

### Threads and fasteners

Capture:

- Thread family: ISO metric, UNC/UNF, ACME/trapezoidal, printed custom, wood screw, self-tap plastic, pipe thread.
- Internal vs external thread and which part owns each side.
- Major diameter, pitch, thread length, hand, start count, lead-in/chamfer, root/crest style.
- Whether threads are printed, cut, tapped, metal insert, or off-the-shelf screw/nut.
- Fastener head style: socket, button, pan, countersunk, flat, hex, thumb screw.
- Access direction and tool clearance.
- Service cycles: self-tap for low cycles, heat-set insert or through-bolt for repeated service.
- Boss OD, pilot hole, clearance hole, counterbore/countersink, insert pocket, captive nut pocket.
- Load path: clamp force, shear, pull-out, torque, thread stripping.

Acceptance examples:

- “4x M3 clearance holes in cover, diameter 3.4 mm ±0.1 mm.”
- “M3 screw primitive decision records `bd_warehouse.fastener.SocketHeadCapScrew` and `ClearanceHole`, or documents a waiver.”
- “4x M3 heat-set pockets in base, insert axis aligned with print Z.”
- “No printed threads below M8 unless explicitly accepted.”
- “Threads have lead-in chamfers and no unsupported knife-edge crests.”

### Gears, pulleys, racks, and drivetrains

Capture:

- Gear type: spur, bevel, worm, rack, pulley, belt, sprocket, ratchet.
- Tooth count, module or diametral pitch, pressure angle, gear ratio, center distance.
- Shaft diameter, bearing type, hub attachment, set screw, key, spline, D-shaft, press fit.
- Backlash target and material/process.
- Load, speed, duty cycle, lubrication, wear surfaces.
- Print orientation: flat gears for tooth profile, layer direction for torque, support avoidance.
- Guards for pinch points.

Acceptance examples:

- “Gear centers equal pitch radius sum plus backlash allowance.”
- “Shaft holes use rotating clearance, not press fit.”
- “Assembly render shows teeth meshed, not overlapping.”
- “Motion check samples at least one full tooth pitch.”

### Snaps, clips, latches, and living hinges

Capture:

- Snap type: cantilever, annular, torsion, latch hook, detent, living hinge.
- One-time vs repeated use and expected cycle count.
- Material and layer orientation relative to flex direction.
- Insertion ramp angle, retention undercut, lock height, deflection, release feature.
- Flex parts that should be excluded from rigid collision checks.
- Failure mode: tab yield, root fracture, accidental release, user pinch.

Acceptance examples:

- “Cantilever tabs are labeled as flex_parts in assembly steps.”
- “Latch has a finger release and no hidden destructive disassembly.”
- “Living hinge not allowed in PLA.”
- “Snap root has a fillet and tab length is at least 12x tab thickness for one-shot use or 18x for repeated use.”

### Fits, tolerances, shrinkage, and calibration

Capture:

- Fit class: press, transition, slide, free, snap, rotating clearance, sealed compression.
- Per-side vs diameter clearance. Record which one is meant.
- Printer/material profile and calibration coupon if known.
- Part size threshold where shrinkage matters.
- Critical dimensions and acceptable tolerance.
- Which side should be adjustable by PARAMS.
- Whether surfaces are as-printed, sanded, tapped, reamed, drilled, heat-set, post-cured, or machined.

Default guidance:

- FDM slip fits need positive per-side clearance.
- Press fits need measured calibration; do not guess for expensive or safety-relevant parts.
- Nylon/PA shrinkage must be considered even for medium parts.
- SLA holes often print undersized and resin shrinkage/post-cure can move fits.
- Long thin parts warp. Treat straightness as a requirement if it matters.

Acceptance examples:

- “Bearing pocket is transition fit with measured material profile, not a generic hole.”
- “All critical fit PARAMS are named and sourced.”
- “Part has a calibration override or documented assumption for press fits.”

### FDM design

Capture:

- Material: PLA, PETG, ABS/ASA, PA/nylon, TPU, filled filament.
- Nozzle, layer height, wall count, infill, chamber, bed adhesion.
- Print orientation per part and show-face orientation.
- Supports and where support scars are acceptable.
- Overhangs, bridges, minimum walls, hole orientation, layer anisotropy.
- Warping risk, brim, elephant foot clearance, seam placement.
- Embedded hardware installation direction.

Rules of thumb from repo refs:

- Minimum wall is usually 1.6 mm for 0.4 mm nozzle FDM.
- Avoid supports on show faces.
- Holes for self-tapping or inserts should usually be perpendicular to layers.
- Tall narrow parts may need brim or alternate orientation.
- Layer lines are weak in Z. Orient load paths accordingly.

### SLA / resin design

Capture:

- Resin family: standard, tough, flexible, biocompatible, high-temp, castable.
- Post-cure and shrinkage expectations.
- Drain holes and hollowing if large solid bodies are present.
- Support contact locations and show faces.
- Minimum wall, minimum pin, brittle snap risk, thread durability.
- Cleanability and uncured resin traps for medical-adjacent forms.

Rules of thumb:

- Avoid thin cantilever snaps in brittle resin unless using a tough/flexible resin and generous radii.
- Add drain/vent holes to hollow volumes.
- Threads and small holes need test coupons or post-machining.
- Support pips ruin cosmetic or sealing surfaces.

### SLS / MJF design

Capture:

- Powder escape holes for enclosed cavities.
- Minimum wall, minimum gap, unsintered powder trapping.
- Nylon shrinkage and part nesting orientation.
- Surface roughness in sliding or sealing fits.
- Dye/finish if cosmetic.

### CNC and machined parts

Capture:

- Material, stock size, datum faces, tool access, setup count.
- Internal corner radii and cutter diameter.
- Threading/tapping specs and depth.
- Tolerance class and surface finish.
- Avoid impossible internal cavities and unreachable features.

Rule: if the user says CNC, do not use 3D-print-only assumptions.

### Sheet metal and laser-cut parts

Capture:

- Material thickness, bend radius, K-factor, grain direction, bend reliefs.
- Flat pattern vs formed geometry.
- Fastener method: PEM inserts, rivets, tabs, slots, welds.
- Laser kerf and tab/slot clearance.

### Bearings, shafts, bushings, and pivots

Capture:

- Bearing model or envelope, shaft diameter, fit class for outer race and inner shaft.
- Rotating vs fixed race, axial retention, preload, lubrication.
- Serviceability and replacement direction.
- Print orientation around bearing pockets.

Acceptance examples:

- “608 bearing pocket is 22 mm nominal with transition fit and retention lip.”
- “Shaft passes through both supports with coaxial clearance.”

### Springs, elastomers, seals, and gaskets

Capture:

- Spring type, free length, compressed length, force, travel, buckling guide.
- O-ring/gasket cross-section, compression percentage, groove dimensions, gland fill.
- TPU/flexible printed parts vs purchased elastomer.
- Fluid, dust, pressure, sterilization, and service life.

### Enclosures and PCB integration

Capture:

- Board outline, thickness, mounting holes, connector positions, component heights.
- Cable insertion/removal direction.
- Button travel, LED/window alignment, light pipes, antenna keepout.
- Lid seam, gasket path, fastener count, service direction.
- Thermal vents, strain relief, labeling, polarity/keying.

### Human factors and safety

Capture:

- Handedness, grip size, glove use, pinch points, sharp edges, accessibility.
- Cleanability, crevice avoidance, color coding, warning labels.
- Forces users can apply by hand and misuse cases.
- Fail-safe behavior: what happens if the part cracks, loosens, or jams.

For medical or aerospace-like prototypes:

- Say explicitly that this is a prototype and not certified.
- Ask for applicable standards only if the user expects compliance.
- Record assumptions and require expert review before real use.
- Prefer conservative radii, redundant retention, inspection access, traceable sources, and no hidden single-point failures.

## Acceptance criteria template

Add this to `projects/<name>/cad/acceptance.json` for non-trivial assemblies:

```json
{
  "schema_version": 1,
  "part_contract": {
    "printed_parts": ["body", "lid", "slider"],
    "forbidden_parts": ["hand", "wall", "wood", "pcb", "screw", "bearing"],
    "reference_geometry": ["pcb", "m3_screws", "bearing_608"]
  },
  "visual": [
    {
      "id": "printed-part-count",
      "criterion": "assembly shows exactly body, lid, and slider as printed parts; reference components are not exported as parts",
      "views": ["ISO", "parts"]
    },
    {
      "id": "interface-visible",
      "criterion": "slider visibly travels in a guided channel without occupying the body wall",
      "views": ["FRONT", "ISO"]
    }
  ],
  "dimensional": [
    {
      "id": "envelope",
      "feature": "bbox",
      "bbox_mm": [100.0, 60.0, 30.0],
      "tol_mm": 0.5,
      "source": "guidelines.md envelope"
    }
  ]
}
```

If the runner does not yet enforce `part_contract` mechanically, the visual review must still judge it explicitly and record PASS/FAIL in `design.md §7 Visual review`.

## CAD-agent workflow guardrails

1. Read this guide when a request includes mating parts, contextual stock material, safety constraints, or undefined “fit”.
2. Write the intent contract before geometry.
3. Refuse to model until every noun has a classification or a recorded assumption.
4. For every mating pair, create an `investigation.json.interfaces[]` entry.
5. For every moving pair, define joints and an `assembly_steps()` check when possible.
6. For every threaded/fastened interface, cite `refs/fasteners.md` or a component datasheet.
7. For every standard mechanical primitive, use `refs/mechanical-primitives.md` and record `investigation.json.standard_primitives`.
8. For every fit, cite `refs/print-constraints.md` or a calibration override.
9. For every flexible/snap feature, cite `refs/assembly-patterns.md` and record flex parts.
10. For every visible product surface, cite `refs/aesthetic-doctrine.md` and name show faces.
11. During visual review, judge the rendered image against the intent contract, not just geometry validity.

## Red flags in generated CAD

- A reference object becomes an exported printed part without permission.
- A purchased screw, bearing, spring, motor, or PCB is modeled as a printable solid instead of a reference keepout.
- Part names encode assumptions: `wood_receiver`, `medical_safe_part`, `aerospace_mount`.
- The model has valid geometry but missing `assemble()` for a multi-part design.
- The assembly is positioned only by raw transforms where joints would be safer.
- `PARAMS` has magic clearances without source comments.
- Functional gears, bearings, threads, keys, or screw holes are hand-approximated while a library primitive exists and no waiver is recorded.
- No `interference_checks()`, `static_checks()`, or `assembly_steps()` for critical fits.
- The final answer says “safe”, “medical grade”, “aerospace grade”, or “certified” without external qualification.

## Final review checklist

Before declaring CAD complete:

- [ ] Every noun is classified.
- [ ] Printed parts match the user’s requested manufacturable objects.
- [ ] Reference geometry is not exported as a printed part unless requested.
- [ ] Every labeled part matches the intent contract.
- [ ] Every mating interface has a tolerance and verification path.
- [ ] Every moving interface has a motion range and collision check or documented reason.
- [ ] Every fastener/thread has source-backed dimensions.
- [ ] Every standard primitive choice is recorded, or a waiver explains the hand-modeled substitute.
- [ ] Every print process assumption is recorded.
- [ ] Every high-consequence use has a prototype-only disclaimer and explicit assumptions.
- [ ] Visual review passes the acceptance criteria, not only the runner.
