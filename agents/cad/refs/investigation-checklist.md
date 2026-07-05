# CAD Investigation Checklist

Adaptive engineering checklist for `/cad-design`. Use this before `model.py` on every non-trivial CAD task. The goal is not to ask every question every time; the goal is to detect relevant domains, gather evidence, and record every critical interface in `cad/investigation.json`.

## 0. Noun classification and intent contract

Before domain-specific investigation, classify every noun in the prompt.
Use `agents/cad/refs/prompting-guide.md` as the source of truth.

| Classification | Meaning |
|---|---|
| `printed_part` | exported part with a stable label in `assemble()` |
| `reference_geometry` | clearance/envelope/spacing context, not exported unless explicitly requested |
| `off_the_shelf_component` | purchased component modeled as keepout/envelope unless exact CAD is available |
| `stock_material` | wood, sheet, tube, extrusion, fabric, foam, gasket sheet, etc. |
| `tooling_fixture` | jig, fixture, mask, mold, print support, calibration block |
| `manufacturing_process` | FDM, SLA, SLS, CNC, laser cut, sheet metal, casting |
| `environment` | heat, fluid, vibration, dust, human contact, sterilization, load case |

If one noun can plausibly occupy two categories, ask before modeling. This is
a blocker because it changes exported geometry. Record the resulting
classification in `guidelines.md §Parts` or `design.md §1 Constraints`.

The intent contract must list printed parts, not-printed references,
interfaces, and acceptance criteria. It is the baseline for visual review.


## 1. Domain detection

Detect domains from the prompt, noun classification, `project.toml`,
`manifest.json`, PCB outputs, existing CAD, notes, sketches, and component
names.

| Signal | Domain |
|---|---|
| PCB, KiCad, `manifest.contract`, buttons, LEDs, batteries, connectors, antennas | `pcb_enclosure` |
| Screws, inserts, nuts, bosses, tabs, clips, glue, snap features | `fasteners` |
| Any mating pair, pocket, lid, button cap, snap, press fit, sliding fit | `fit_tolerance` |
| FDM, SLA, SLS, CNC, laser cut, sheet metal, material, layer height, nozzle, support, bridge, wall, shrinkage | `print_process` |
| Visible object, product form, cosmetic face, seam, finish, texture | `aesthetic` |
| Shaft, bearing, gear, pulley, rack, hinge, latch, slider, spring, repeated motion | `mechanical_motion` |
| Named purchased part, module, motor, sensor, switch, connector, fastener, bearing, seal, O-ring, spring, gear | `off_the_shelf_components` |
| Wood, sheet metal, extrusion, stock tubing, fabric, foam, gasket sheet, wall, shelf, hand, body, vehicle, aircraft, medical context | `context_reference` |

Record the detected list in `investigation.json.domains_detected`. `context_reference`
is an investigation domain for classification/acceptance; it does not imply
the context should be exported as a printed part.

## 2. Questioning rule

Ask only questions that close a real investigation gap. Ask one question per turn. Prefer multiple-choice. Record each question in `investigation.json.questions` with:

- `id`
- `domain`
- exact question text
- answer
- reason the answer affects the design

## 3. Component evidence

For every off-the-shelf component that affects geometry, record a component entry with:

- dimensions or envelope,
- source path or URL,
- confidence (`HIGH`, `MED`, `LOW`),
- insertion/removal direction when it affects assembly,
- keepouts when specified by a datasheet or footprint.

Source priority:

1. Manufacturer STEP model or datasheet drawing.
2. KiCad footprint courtyard and pad geometry.
3. Existing project manifest or PCB placement output.
4. Reference doc in `agents/cad/refs/`.
5. Explicit user answer.
6. Educated assumption with confidence and reason.


## 3.5 Standard primitive evidence

Before hand-modeling functional standard geometry, check `agents/cad/refs/mechanical-primitives.md`.

Record each required library decision in `investigation.json.standard_primitives`:

- `id`
- `domain`
- `item`
- `canonical_api`
- `source`
- `status`: `use` or `waived`
- `waiver` when `status` is `waived`
- `confidence`

Required topics include fasteners and holes, printed or tapped threads, spur gears, bearings, bushings, keyed shafts, pipe/flange systems, and standard robotics/gantry components. A manually approximated standard primitive is acceptable only when the waiver explains the constraint and the acceptance criteria avoid claiming unverified mechanical performance.

## 4. Interface and tolerance evidence

Every mating pair needs an `interfaces[]` entry. Include:

- `id`
- `domain`
- `type`
- `parts`
- nominal dimensions
- clearance or interference in `tolerance_mm`
- source
- confidence
- verification note that connects the tolerance to a planned `PARAMS` value or feature.

Common interface types:

- `slip_fit`
- `clearance_fit`
- `press_fit`
- `snap_fit`
- `self_tap_screw`
- `threaded_insert`
- `through_bolt`
- `sliding_fit`
- `rotating_clearance`
- `component_keepout`
- `pcb_retention`

## 5. PCB enclosure evidence

When `pcb_enclosure` is detected, capture:

- board outline, thickness, origin, coordinate convention,
- mounting holes or retention strategy,
- component top/bottom envelopes,
- connector access envelope and cable insertion direction,
- button/plunger travel and clearance,
- LED/window/light-pipe alignment,
- battery access and removal direction,
- antenna, thermal, and high-voltage keepouts when present.

At least one interface must explain PCB retention or mounting.

## 6. Fastener and service evidence

When `fasteners` is detected, capture:

- thread size,
- fastening strategy,
- pilot hole or clearance hole,
- head clearance, counterbore, or countersink,
- boss or insert geometry,
- access direction,
- reachability after assembly,
- service-cycle rationale.

Self-tap screws are acceptable for low service cycles. Heat-set inserts or through-bolts are preferred for repeated service or higher torque.

## 7. Mechanical motion evidence

When `mechanical_motion` is detected, capture:

- motion direction,
- travel range,
- stop positions,
- clearance or interference,
- expected cycle count,
- wear surface material,
- replacement or service path.

Avoid hidden sliding or rotating contacts without a tolerance entry.

## 8. Print-process evidence

When `print_process` is detected, capture:

- process: FDM, SLA, SLS, CNC, or explicit default,
- material,
- nozzle and layer height for FDM when known,
- wall minimum,
- overhang limit,
- bridge span limit,
- support strategy,
- print orientation per part,
- tolerance basis from `refs/print-constraints.md` or a project-specific printer/material profile.

## 9. Aesthetic evidence

When `aesthetic` is detected, capture:

- show faces,
- hidden faces,
- seam strategy,
- fastener visibility,
- fillet/chamfer family,
- grid/alignment rule,
- cutout framing,
- print orientation as a visual choice.

Aesthetic choices still create interfaces: seams, visible screw heads, button caps, windows, and textured faces need dimensions or tolerances when they mate with another part.

## 10. Assumptions

Use `assumptions[]` for values that are not fully sourced. A LOW-confidence assumption must either be resolved or explicitly accepted by the user before modeling proceeds. Advisory mode allows proceeding with warnings, but the warning must also appear in `design.md §5 Open questions`.
