"""Pydantic models for projects/<name>/manifest.json.

Single source of truth for the cross-agent contract. Every read and write
of a manifest goes through these models. Schema version is on the
Manifest root; bump it when making breaking changes and add a migration
in `migrate()`.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PositiveFloat,
    PositiveInt,
    field_serializer,
    model_validator,
)


SchemaVersion = Literal[1, 2, 3]
AgentStatus = Literal["ok", "error", "skipped"]
TierUsed = Literal["autonomous", "handoff"]
Side = Literal["north", "south", "east", "west"]

XY = Annotated[list[float], Field(min_length=2, max_length=2)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MountingHole(_Strict):
    id: str
    xy_mm: XY
    diameter_mm: PositiveFloat


class Connector(_Strict):
    id: str
    side: Side
    xy_mm: XY
    footprint_size_mm: Annotated[list[float], Field(min_length=2, max_length=2)]
    max_height_mm: PositiveFloat


class HeightBudget(_Strict):
    top: PositiveFloat
    bottom: PositiveFloat


class Contract(_Strict):
    board_outline_dxf: str | None = None
    board_thickness_mm: PositiveFloat = 1.6
    mounting_holes: list[MountingHole] = Field(default_factory=list)
    connectors: list[Connector] = Field(default_factory=list)
    max_component_height_mm: HeightBudget | None = None


class MaterialProfile(_Strict):
    material: str
    layer_mm: float | None = None
    slip_per_side_mm: float | None = None
    press_per_side_mm: float | None = None
    max_overhang_deg: float | None = None
    max_bridge_mm: float | None = None
    transition_per_side_mm: float | None = None
    free_per_side_mm: float | None = None
    snap_clearance_mm: float | None = None
    heatset_m3_pilot_mm: float | None = None
    clearance_m3_diameter_mm: float | None = None
    heatset_vendor: str | None = None


class CadConfig(_Strict):
    material_profile: MaterialProfile | None = None


class HoleSummary(_Strict):
    diameter_mm: PositiveFloat
    count: PositiveInt


class FilletSummary(_Strict):
    radius_mm: PositiveFloat
    count: PositiveInt


class PartRecord(_Strict):
    stl: str
    step: str | None = None   # absent unless the run exported STEP (--step or FreeCAD phase)
    png: str
    png_shaded: str | None = None
    bbox_mm: Annotated[list[float], Field(min_length=3, max_length=3)]
    parent: str | None = None
    regenerated: bool
    # v3:
    holes: list[HoleSummary] = Field(default_factory=list)
    fillets: list[FilletSummary] = Field(default_factory=list)
    features_json: str | None = None
    inspection_json: str | None = None
    drawing_svg: str | None = None
    drawing_dxf: str | None = None
    drawing_png: str | None = None
    drawing_dims_json: str | None = None
    drawing_lint_json: str | None = None


class AgentRecord(_Strict):
    last_run: str
    status: AgentStatus
    tier_used: TierUsed | None = None  # PCB-specific; ignored elsewhere
    exports: dict[str, str] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


class CadAgentRecord(AgentRecord):
    parts: dict[str, PartRecord] = Field(default_factory=dict)
    assembly: dict[str, str] = Field(default_factory=dict)


class Manifest(_Strict):
    schema_version: SchemaVersion
    project_name: str
    agents: dict[str, AgentRecord] = Field(default_factory=dict)
    contract: Contract | None = None
    cad: CadConfig | None = None

    @field_serializer("agents")
    def _serialize_agents(self, agents: dict[str, AgentRecord], _info):
        """Preserve CadAgentRecord polymorphic fields when serializing.

        The static type is `dict[str, AgentRecord]`, so pydantic's default
        serializer would drop `parts` and `assembly` from a CadAgentRecord.
        Use each record's concrete type for dumping.
        """
        return {
            name: rec.model_dump(mode="json") if isinstance(rec, BaseModel) else rec
            for name, rec in agents.items()
        }

    @model_validator(mode="before")
    @classmethod
    def _coerce_cad_agent_record(cls, data):
        """Re-validate the `cad` agent slot as CadAgentRecord.

        AgentRecord uses extra="forbid", so the polymorphic CadAgentRecord
        fields (`parts`, `assembly`) would be rejected by the generic
        dict[str, AgentRecord] validator. Pre-validate the cad slot here so
        the resulting model preserves the part registry.
        """
        if not isinstance(data, dict):
            return data
        agents = data.get("agents")
        if not isinstance(agents, dict):
            return data
        cad_raw = agents.get("cad")
        if not isinstance(cad_raw, dict):
            return data
        new_agents = dict(agents)
        new_agents["cad"] = CadAgentRecord.model_validate(cad_raw)
        new_data = dict(data)
        new_data["agents"] = new_agents
        return new_data


def migrate(raw: dict) -> dict:
    """Migrate older manifest dicts to the current schema version (3).

    v1 → v2: lift `agents.cad` (an AgentRecord shape) into a CadAgentRecord
    shape by adding empty `parts` and `assembly` dicts.
    v2 → v3: bump schema_version. PartRecord gains `holes`, `fillets`,
    `features_json`; all default-safe so the raw v2 dict deserializes into
    a v3 PartRecord without modification.
    """
    sv = raw.get("schema_version")
    if sv == 3:
        return raw
    if sv == 2:
        out = dict(raw)
        out["schema_version"] = 3
        return out
    if sv == 1:
        out = dict(raw)
        out["schema_version"] = 3
        agents = dict(out.get("agents", {}))
        cad = agents.get("cad")
        if cad is not None:
            cad = dict(cad)
            cad.setdefault("parts", {})
            cad.setdefault("assembly", {})
            agents["cad"] = cad
        out["agents"] = agents
        return out
    raise ValueError(f"unsupported manifest schema_version: {sv!r}")
