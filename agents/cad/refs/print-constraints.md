# Print Constraints

FDM print rules of thumb for PLA, PETG, and PA (nylon). All dimensions assume a 0.4 mm nozzle and 0.2 mm layer height unless noted. These are the **defaults the cad-design skill assumes** in autonomous mode; override per-project in `project.toml` if needed.

## The numbers

| Parameter | PLA | PETG | PA (nylon) |
|-----------|-----|------|------------|
| Max overhang from vertical | 60° | 55° | 50° |
| Min wall thickness | 1.6 mm (4× 0.4 nozzle) | 1.6 | 2.0 |
| Bridge max span (no supports) | 10 mm | 8 | 6 |
| Layer height (default) | 0.2 mm | 0.2 | 0.2 |
| FDM tolerance (clearance per side, slip fit) | 0.2 mm | 0.2 | 0.3 |
| Recommended interference (per side, press fit) | 0.05 mm | 0.10 | 0.10 |
| Min embossed/debossed feature depth | 0.4 mm (2 layers) | 0.4 | 0.4 |
| Min printable text height | 4 mm chars; 1 mm stroke | 4 mm; 1 mm | 5 mm; 1.2 mm |

## How to read these

- **Max overhang** is from vertical, where 0° is a vertical wall and 90° is a horizontal ceiling. PLA tolerates 60° overhangs without supports; steeper than that needs supports or a redesign.
- **Min wall thickness** is what the slicer can produce reliably without gaps. With a 0.4 mm nozzle, 1.6 mm = 4 perimeters and is the default safe minimum.
- **FDM tolerance** is how much extra clearance to add on a *slip fit* (PCB pocket, lid recess) so the parts go together without binding. Add this **per side** — a 50 mm part needs a 50.4 mm pocket.
- **Interference** is for *press fits* (button cap onto switch plunger): undersize by this amount to grip without splitting.

## Supports — when, what kind, what they ruin

Use supports when:
- An overhang exceeds the material's max angle.
- A bridge is longer than the material's span limit.
- A horizontal ceiling exists with no other support beneath it.

Avoid supports on **show faces**. The contact layer always shows. If the show face needs to be down (overhanging), reorient the print so the show face is up or vertical.

Tree supports are gentler than grid supports for organic surfaces but slower to slice and harder to remove from deep cavities.

## Bed adhesion

- **PLA:** brim of 5 mm for tall narrow parts; raft only if the bed is wonky.
- **PETG:** glue stick on glass; brim helps with cooling-induced corner lift.
- **PA:** heated bed ≥ 80 °C, glue, fully enclosed printer.

## Shrinkage

| Material | Linear shrinkage | When it matters |
|----------|------------------|-----------------|
| PLA      | ~0.3 %           | Rarely — only on parts > 200 mm |
| PETG     | ~0.5 %           | Press-fit tolerance starts to matter > 80 mm |
| PA       | 1.0–1.5 %        | Always; size up by 1 % for fits |

For the cad-design skill: ignore shrinkage on parts < 100 mm in PLA. Flag it explicitly in `design.md` §4 Decisions if dimensions exceed the threshold or if material is PA.

## Fit classes — per-side clearances and absolute diameters

Values mirror `agents/cad/checks/defaults.py`. Update both when changing.
LLM-authored `model.py` MUST read these via
`profile.fit(FitClass.<NAME>)` rather than hardcoding numbers.

Heat-set pilots are pinned to **McMaster 92160A130 M3 brass short**
inserts (4.0 mm short body). Projects using a different vendor must
declare an override in `projects/<name>/cad/calibration.json`.

| Material | SLIDE (per side) | PRESS (per side) | TRANSITION | FREE | SNAP | HEATSET_M3 (Ø) | CLEARANCE_M3 (Ø) |
|---|---|---|---|---|---|---|---|
| PLA  | 0.20 | −0.05 | 0.10 | 0.30 | 0.30 | 4.0 | 3.4 |
| PETG | 0.20 | −0.10 | 0.10 | 0.30 | 0.40 | 4.1 | 3.4 |
| PA   | 0.30 | −0.10 | 0.15 | 0.45 | 0.50 | 4.1 | 3.4 |
| ABS  | 0.20 | −0.10 | 0.10 | 0.35 | 0.40 | 4.1 | 3.4 |

Negative PRESS values are interference (the press-fit shaft is smaller
than the bore by |value| per side). Sources: AON3D engineering fits
guide, Protolabs FDM tolerance pages, CNC Kitchen heat-set tests, Prusa
calibration thread averages. Override per-project via
`calibration.json` when a measured calibration exists.
