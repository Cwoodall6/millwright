"""Advisory validation for CAD investigation packs.

`projects/<name>/cad/investigation.json` records the engineering evidence
that the CAD skill gathered before writing model.py. This module validates
that artifact structurally and emits advisory warnings for missing evidence.
It does not validate geometry and it does not gate `mech cad`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError


Domain = Literal[
    "pcb_enclosure",
    "fasteners",
    "fit_tolerance",
    "print_process",
    "aesthetic",
    "mechanical_motion",
    "off_the_shelf_components",
    "context_reference",
]
Confidence = Literal["HIGH", "MED", "LOW"]
ReportStatus = Literal["ok", "warning"]
JsonScalar = str | int | float | bool | None
JsonMap = dict[str, JsonScalar]

PrimitiveDecisionStatus = Literal["use", "waived"]


class InvestigationLoadError(ValueError):
    """Raised when investigation.json exists but cannot be parsed or validated."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Question(_Strict):
    id: str
    domain: Domain
    question: str
    answer: str
    reason: str = ""
    notes: str = ""


class Component(_Strict):
    id: str
    name: str
    domain: Domain | None = None
    source: str = ""
    confidence: Confidence | None = None
    dimensions_mm: JsonMap = Field(default_factory=dict)
    keepouts_mm: JsonMap = Field(default_factory=dict)
    notes: str = ""


class Interface(_Strict):
    id: str
    domain: Domain
    type: str
    parts: list[str] = Field(default_factory=list)
    nominal_mm: JsonMap = Field(default_factory=dict)
    tolerance_mm: JsonMap = Field(default_factory=dict)
    source: str = ""
    confidence: Confidence | None = None
    verification: str = ""
    access: JsonMap = Field(default_factory=dict)
    notes: str = ""


class Assumption(_Strict):
    id: str
    domain: Domain
    value: Any
    confidence: Confidence | None = None
    reason: str = ""
    accepted_by_user: bool = False
    notes: str = ""


class PrimitiveDecision(_Strict):
    id: str
    domain: Domain
    item: str
    canonical_api: str = ""
    source: str = ""
    status: PrimitiveDecisionStatus = "use"
    waiver: str = ""
    confidence: Confidence | None = None
    notes: str = ""

class InvestigationWarning(_Strict):
    code: str
    path: str = ""
    message: str


class ValidationSummary(_Strict):
    checked_at: str = ""
    status: ReportStatus
    warning_count: int


class InvestigationPack(_Strict):
    schema_version: Literal[1]
    project: str
    mode: Literal["advisory"]
    domains_detected: list[Domain]
    questions: list[Question]
    components: list[Component]
    interfaces: list[Interface]
    assumptions: list[Assumption]
    standard_primitives: list[PrimitiveDecision] = Field(default_factory=list)
    warnings: list[InvestigationWarning]
    validation: ValidationSummary | None


class CheckWarning(_Strict):
    code: str
    path: str = ""
    message: str


class CheckReport(_Strict):
    status: ReportStatus
    warnings: list[CheckWarning] = Field(default_factory=list)


def load_pack(path: Path) -> InvestigationPack:
    """Load and strictly validate an investigation pack."""
    try:
        raw = json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        raise InvestigationLoadError(f"{path}: invalid JSON: {exc}") from exc
    try:
        return InvestigationPack.model_validate(raw)
    except ValidationError as exc:
        raise InvestigationLoadError(f"{path}: schema error: {exc}") from exc


def validate_project(project_root: Path) -> CheckReport:
    """Validate `project_root/cad/investigation.json` and return advisory warnings."""
    pack_path = Path(project_root) / "cad" / "investigation.json"
    if not pack_path.exists():
        return _report(
            [
                _warning(
                    "missing_investigation_pack",
                    "cad/investigation.json",
                    "No CAD investigation pack exists yet.",
                )
            ]
        )
    report = validate_pack(load_pack(pack_path))
    acceptance_warnings = _validate_acceptance(Path(project_root) / "cad" / "acceptance.json")
    if acceptance_warnings:
        return _report(list(report.warnings) + acceptance_warnings)
    return report


def _validate_acceptance(path: Path) -> list[CheckWarning]:
    """Advisory checks on acceptance.json (the Phase 5 visual-review contract)."""
    import json as _json

    if not path.exists():
        return [_warning(
            "missing_acceptance_criteria", "cad/acceptance.json",
            "No acceptance.json - Phase 5's visual review loop has nothing to judge against.",
        )]
    try:
        data = _json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [_warning(
            "invalid_acceptance_criteria", "cad/acceptance.json",
            f"acceptance.json unreadable: {exc}",
        )]
    warnings: list[CheckWarning] = []
    visual = data.get("visual") if isinstance(data, dict) else None
    if not isinstance(visual, list) or len(visual) < 3:
        warnings.append(_warning(
            "too_few_visual_criteria", "cad/acceptance.json",
            f"acceptance.json has {len(visual) if isinstance(visual, list) else 0} visual "
            "criteria; the skill requires 3-8 falsifiable items.",
        ))
    else:
        for i, item in enumerate(visual):
            if not isinstance(item, dict) or not item.get("criterion") or not item.get("views"):
                warnings.append(_warning(
                    "malformed_visual_criterion", f"cad/acceptance.json visual[{i}]",
                    "Each visual item needs 'id', 'criterion', and 'views' (named render views).",
                ))
    return warnings


def validate_pack(pack: InvestigationPack) -> CheckReport:
    """Run advisory completeness checks on a parsed investigation pack."""
    warnings: list[CheckWarning] = []

    for index, component in enumerate(pack.components):
        missing = []
        if not component.source:
            missing.append("source")
        if component.confidence is None:
            missing.append("confidence")
        if missing:
            warnings.append(
                _warning(
                    "missing_component_source",
                    f"components[{index}]",
                    f"Component {component.id!r} is missing {', '.join(missing)}.",
                )
            )

    for index, interface in enumerate(pack.interfaces):
        if not interface.tolerance_mm:
            warnings.append(
                _warning(
                    "missing_interface_tolerance",
                    f"interfaces[{index}]",
                    f"Interface {interface.id!r} has no tolerance_mm values.",
                )
            )
        missing = []
        if not interface.source:
            missing.append("source")
        if interface.confidence is None:
            missing.append("confidence")
        if missing:
            warnings.append(
                _warning(
                    "missing_interface_source",
                    f"interfaces[{index}]",
                    f"Interface {interface.id!r} is missing {', '.join(missing)}.",
                )
            )

    for index, assumption in enumerate(pack.assumptions):
        if assumption.confidence == "LOW" and not assumption.accepted_by_user:
            warnings.append(
                _warning(
                    "low_confidence_unaccepted_assumption",
                    f"assumptions[{index}]",
                    f"LOW-confidence assumption {assumption.id!r} has not been accepted by the user.",
                )
            )

    for index, domain in enumerate(pack.domains_detected):
        if not _has_domain_evidence(pack, domain):
            warnings.append(
                _warning(
                    "missing_detected_domain_evidence",
                    f"domains_detected[{index}]",
                    f"Detected domain {domain!r} has no matching question, component, interface, or assumption evidence.",
                )
            )

    if "pcb_enclosure" in pack.domains_detected and not _has_pcb_retention_strategy(pack):
        warnings.append(
            _warning(
                "pcb_missing_retention_strategy",
                "interfaces",
                "PCB enclosure domain is detected, but no PCB retention or mounting interface is recorded.",
            )
        )

    if "fasteners" in pack.domains_detected:
        for index, interface in _fastener_interfaces(pack):
            reachable = interface.access.get("reachable", interface.access.get("reachability"))
            direction = interface.access.get("direction", interface.access.get("access_direction"))
            if direction in (None, "") or reachable is not True:
                warnings.append(
                    _warning(
                        "fastener_missing_access",
                        f"interfaces[{index}]",
                        f"Fastener interface {interface.id!r} must record access direction and reachable=true.",
                    )
                )

    for topic, canonical_api in _primitive_topics_requiring_decision(pack).items():
        if not _has_primitive_decision(pack, topic):
            warnings.append(
                _warning(
                    "missing_standard_primitive_decision",
                    "standard_primitives",
                    f"{topic!r} appears in the investigation, but no standard primitive decision records {canonical_api} or a documented waiver.",
                )
            )
        for index, decision in enumerate(pack.standard_primitives):
            if topic in _primitive_decision_blob(decision):
                if decision.status == "use" and (not decision.canonical_api or not decision.source):
                    warnings.append(
                        _warning(
                            "incomplete_standard_primitive_decision",
                            f"standard_primitives[{index}]",
                            f"Primitive decision {decision.id!r} must record canonical_api and source.",
                        )
                    )
                if decision.status == "waived" and not decision.waiver:
                    warnings.append(
                        _warning(
                            "missing_standard_primitive_waiver",
                            f"standard_primitives[{index}]",
                            f"Primitive decision {decision.id!r} waives the standard primitive but does not explain why.",
                        )
                    )

    if "print_process" in pack.domains_detected and not _has_print_process_basis(pack):
        warnings.append(
            _warning(
                "print_process_missing_basis",
                "domains_detected",
                "Print process domain is detected, but no material/process tolerance basis is recorded.",
            )
        )

    return _report(warnings)


def format_report(report: CheckReport) -> str:
    """Format a check report for human CLI output."""
    lines = [f"cad-check: {report.status}"]
    for warning in report.warnings:
        location = f" [{warning.path}]" if warning.path else ""
        lines.append(f"- {warning.code}{location}: {warning.message}")
    return "\n".join(lines)


def _report(warnings: list[CheckWarning]) -> CheckReport:
    return CheckReport(status="warning" if warnings else "ok", warnings=warnings)


def _warning(code: str, path: str, message: str) -> CheckWarning:
    return CheckWarning(code=code, path=path, message=message)


def _has_domain_evidence(pack: InvestigationPack, domain: Domain) -> bool:
    if domain == "off_the_shelf_components":
        return bool(pack.components)
    if domain == "fit_tolerance":
        return any(interface.tolerance_mm for interface in pack.interfaces)
    return any(question.domain == domain for question in pack.questions) or any(
        component.domain == domain for component in pack.components
    ) or any(interface.domain == domain for interface in pack.interfaces) or any(
        assumption.domain == domain for assumption in pack.assumptions
    ) or any(decision.domain == domain for decision in pack.standard_primitives)


def _has_pcb_retention_strategy(pack: InvestigationPack) -> bool:
    retention_words = ("retention", "mount", "standoff", "clip", "ledge")
    return any(
        "pcb" in _interface_blob(interface)
        and any(word in _interface_blob(interface) for word in retention_words)
        for interface in pack.interfaces
    )


def _fastener_interfaces(pack: InvestigationPack) -> list[tuple[int, Interface]]:
    words = ("fastener", "screw", "insert", "bolt", "nut")
    matches: list[tuple[int, Interface]] = []
    for index, interface in enumerate(pack.interfaces):
        blob = _interface_blob(interface)
        if interface.domain == "fasteners" or any(word in blob for word in words):
            matches.append((index, interface))
    return matches


def _has_print_process_basis(pack: InvestigationPack) -> bool:
    return any(
        interface.domain == "print_process" and interface.source and interface.tolerance_mm
        for interface in pack.interfaces
    ) or any(
        "print-constraints" in interface.source.lower() and interface.tolerance_mm
        for interface in pack.interfaces
    ) or any(
        assumption.domain == "print_process" and assumption.confidence is not None and bool(assumption.reason)
        for assumption in pack.assumptions
    )


def _primitive_topics_requiring_decision(pack: InvestigationPack) -> dict[str, str]:
    text = _pack_blob(pack)
    topics: dict[str, str] = {}
    if "fasteners" in pack.domains_detected or _contains_any(
        text, ("screw", "insert", "nut", "bolt", "fastener", "heat-set", "clearance hole")
    ):
        topics["fastener"] = "bd_warehouse.fastener helpers"
    if _contains_any(text, ("gear", "pinion", "rack")):
        topics["gear"] = "bd_warehouse.gear.SpurGear or SpurGearPlan"
    if _contains_any(text, ("bearing", "bushing")):
        topics["bearing"] = "bd_warehouse.bearing helpers"
    if _contains_any(text, ("thread", "threaded", "tap hole", "self-tap")):
        topics["thread"] = "bd_warehouse.thread or bd_warehouse.fastener.ThreadedHole"
    if _contains_any(text, ("shaft key", "keyway", "broach")):
        topics["keyway"] = "bd_warehouse.shaft_key helpers"
    return topics


def _has_primitive_decision(pack: InvestigationPack, topic: str) -> bool:
    for decision in pack.standard_primitives:
        blob = _primitive_decision_blob(decision)
        if _primitive_decision_matches(topic, blob) and (
            (decision.status == "use" and decision.canonical_api and decision.source)
            or (decision.status == "waived" and decision.waiver)
        ):
            return True
    return False


def _primitive_decision_matches(topic: str, blob: str) -> bool:
    aliases = {
        "fastener": ("fastener", "screw", "insert", "hole", "nut", "bolt"),
        "gear": ("gear", "pinion", "rack", "spurgear"),
        "bearing": ("bearing", "bushing", "pressfit"),
        "thread": ("thread", "tap", "fastener", "insert", "hole", "isothread"),
        "keyway": ("keyway", "shaftkey", "shaft key", "broach"),
    }
    return any(alias in blob for alias in aliases.get(topic, (topic,)))


def _pack_blob(pack: InvestigationPack) -> str:
    values: list[str] = [*pack.domains_detected]
    for question in pack.questions:
        values.extend([question.id, question.domain, question.question, question.answer, question.reason, question.notes])
    for component in pack.components:
        values.extend([component.id, component.name, component.domain or "", component.source, component.notes])
    for interface in pack.interfaces:
        values.append(_interface_blob(interface))
    for assumption in pack.assumptions:
        values.extend([assumption.id, assumption.domain, str(assumption.value), assumption.reason, assumption.notes])
    for decision in pack.standard_primitives:
        values.append(_primitive_decision_blob(decision))
    return " ".join(value.lower() for value in values if value)


def _primitive_decision_blob(decision: PrimitiveDecision) -> str:
    values = [
        decision.id,
        decision.domain,
        decision.item,
        decision.canonical_api,
        decision.source,
        decision.status,
        decision.waiver,
        decision.notes,
    ]
    return " ".join(value.lower() for value in values if value)


def _contains_any(text: str, words: tuple[str, ...]) -> bool:
    return any(word in text for word in words)


def _interface_blob(interface: Interface) -> str:
    values: list[str] = [
        interface.id,
        interface.domain,
        interface.type,
        interface.source,
        interface.verification,
        interface.notes,
        *interface.parts,
    ]
    for key, value in interface.access.items():
        values.append(str(key))
        values.append(str(value))
    return " ".join(value.lower() for value in values if value)
