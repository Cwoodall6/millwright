# Millwright

Parametric CAD agent for mechatronics projects.

Millwright owns the CAD and CAD-mini workflows: build123d models, named part
exports, printability checks, FreeCAD assembly checks, renderers, templates, and
CAD reference docs.

This first public split is transitional. The current implementation remains
available under `agents.cad.*` and `agents.cad_mini.*`; the future package names
`millwright.cad.*` and `millwright.cad_mini.*` are compatibility aliases so
downstream code can migrate incrementally.

