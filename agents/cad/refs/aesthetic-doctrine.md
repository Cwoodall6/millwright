# Aesthetic Doctrine

Eight rules for making FDM-printed parts that look deliberate. Build123d is a kernel modeller, so this is about **form** — edges, orientation, proportion, hierarchy, and surface treatment — not materials, color, or rendering.

The cad-design skill applies these in Phase 3 (Plan → Aesthetic decisions) and Phase 5 (Review → Aesthetic checklist). Each project picks specific values within the doctrine; the rules below are the principles, not the values.

---

## 1. Edge treatment

Cosmetic exterior edges get a fillet or chamfer. Functional/structural edges (mating surfaces, screw bosses, internal ribs) stay sharp. Pick **one fillet-radius family per project** (e.g. 0.5 / 1 / 2 / 4 mm) and only use values from it.

**DO:** All exterior visible edges = 1 mm fillet. Primary mass corners (the four vertical case edges) = 2 mm fillet for visual hierarchy.

**DON'T:** Random orphan radii. A 0.7 mm fillet next to a 1 mm fillet next to a 1.5 mm fillet reads as "Claude was guessing." Pick the family. Stick to it.

**Why fillets, not chamfers?** Fillets photograph and feel better on FDM (they hide layer line transitions). Chamfers can look sharp and intentional on flat-walled designs; pick one and commit per project.

---

## 2. Show faces vs hidden faces

Every part has show faces (visible from the user) and hidden faces (covered by another part, against the wall, or facing the bed). Show faces get edge treatment, deliberate features, and brand text. Hidden faces stay utilitarian — visible screw heads, vents, raw layer lines are all fine there.

**DO:** Name them explicitly in `design.md §3.5`. ("Show: top, front, sides. Hidden: bottom (covered by lid), back (against wall).")

**DON'T:** Treat every face the same. Filleting every interior edge wastes time and weakens the case; leaving the show face raw makes the project look like a prototype.

---

## 3. Print-orientation as design

FDM layer lines are unavoidable; on vertical surfaces they appear as horizontal bands. Pick the orientation where those bands **become a deliberate part of the form** — running parallel to a primary edge, framing a cosmetic feature, reinforcing horizontal symmetry.

**DO:** Print the lid outside-up. Layer lines on the show face run horizontal, parallel to the LED window's long edge. Reads as deliberate banding.

**DON'T:** Print the lid show-face-down to hide layer lines. The show face becomes the support-contact face — looks worse than visible bands ever could.

**Don't ever:** Print so layer lines cut diagonally across a curved show face. They scar the surface.

---

## 4. Proportion and grids

Pick an alignment grid per project (5 mm typical). All cosmetic feature positions snap to it. PCB-driven positions (mounting holes, connectors from `manifest.contract`) override the grid where they conflict.

Wall thicknesses follow a small set: 1.6 / 2.4 / 3.2 mm (multiples of nozzle width). Don't mix 2.0 mm walls with 2.4 mm walls.

**DO:** Button cap centered at (0, 15) on the 5 mm grid. LED window width = 40 mm = 8 grid units.

**DON'T:** A button at (0, 14.7) because "the math worked out that way." Round to the grid.

---

## 5. Negative space

Cutouts (LED windows, vents, slots, USB cutouts) are part of the design, not afterthoughts. **Always frame them** with a chamfer or recess — gives the cutout a defined edge and softens the transition from solid to void.

Pattern grilles (vents, speaker holes) must respect both:
- Min wall thickness between holes (PLA: 1.6 mm)
- A visual rhythm — even spacing, even size, aligned to the grid.

**DO:** LED window 40 × 16 mm, framed with a 0.6 mm × 1 mm recess. USB cutout has a 0.4 mm chamfer on its mouth.

**DON'T:** A raw rectangular hole punched through a wall. Reads as unfinished.

---

## 6. Symmetry default + intentional asymmetry rule

Default to **bilateral symmetry on the cosmetic axis** (usually Y, the front-back axis). Asymmetries must be **obviously purposeful** — driven by a function the user can see.

A USB-C cutout on the south side: OK (the cable has to come out somewhere). A status LED 3 mm to the right of center: not OK (looks like a mistake). A button slightly off-center for thumb access: OK only if the offset is large enough to read as deliberate (≥ 5 mm).

**DO:** Symmetric layout with a single intentional break.

**DON'T:** Subtle asymmetries that read as alignment errors.

---

## 7. Hierarchy of form

Decompose the design into:
- **Primary mass** — the body, the dominant volume.
- **Secondary forms** — plinths, extensions, mounting flanges. Visually subordinate.
- **Tertiary details** — button caps, LED windows, vents, branding.

Edge treatment scales with hierarchy: bigger fillets on primary, smaller on tertiary. A 4 mm fillet on a button cap looks gummy; a 1 mm fillet on the case body looks unfinished.

**DO:** Case body fillets 2 mm. Plinth fillets 1 mm. Button cap edges 0.5 mm.

**DON'T:** One uniform fillet radius across all hierarchies — flattens the visual stack.

---

## 8. Embossed and debossed text

Sans-serif. Min stroke 1 mm. Min character height 4 mm. Depth 0.6 mm (= 3 layer lines at 0.2 mm — readable without screaming).

Placement:
- **Hidden face** — branding, project name, revision number, date. Debossed. Doesn't compete with visible features.
- **Show face** — only for callouts that need to be visible (button labels, mode indicators). Use sparingly. Prefer debossed (recessed) over embossed (proud) — debossed catches shadow and reads cleanly; embossed gets dirty and snags.

**DO:** "PomodoroPico v2 — 2026-04" debossed on the lid inside.

**DON'T:** Branding on the show face unless it's a deliberate design element. Don't use serif fonts (the serifs are sub-min stroke and disappear). Don't go below 4 mm characters (illegible on FDM).

---

## How to use this

1. **Phase 3 of cad-design** — pick this project's specific values: fillet family, alignment grid, show/hidden face mapping, print-orientation reasoning, symmetry axis, text placement. Record in `design.md §3.5`.
2. **Phase 4** — every cosmetic fillet/chamfer in `model.py` cites this doc in its source comment, e.g. `"fillet_outer": 1.0,  # cosmetic exterior — refs/aesthetic-doctrine.md fillet family`.
3. **Phase 5** — run the aesthetic checklist in the SKILL.md before invoking the runner.

These are defaults. Override per-project in `design.md §4 Decisions` with reasoning ("project is meant to look industrial; sharp edges throughout, no fillets").

Rules 1 (fillet family) and 4 (grids/dimensions) are now machine-checked by the runner: declare `FILLET_FAMILY = [<radii>]` in `model.py` (the `fillet_family` check warns on orphan radii) and put motif dimensions in `acceptance.json.dimensional` (the `dimension_audit` check blocks on divergence). The rest are judged in the Phase 5 visual review loop against `acceptance.json.visual`.
