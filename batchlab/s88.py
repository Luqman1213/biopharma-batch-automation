"""ISA-88 (S88) recipe model and validation.

A master recipe is a procedure -> unit procedures -> operations -> phases. Equipment
phases are what the control system actually executes, so the recipe is the contract between
process development and automation. Most batch-record problems start as a recipe that was
never validated against the equipment: a phase addressing a unit that cannot run it, a
parameter with no limits, or limits that do not contain the setpoint.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


class RecipeError(ValueError):
    """Raised when a recipe violates the S88 model or the equipment it targets."""


@dataclass(frozen=True)
class Parameter:
    name: str
    setpoint: float
    low: float
    high: float
    unit: str
    tag: str = ""              # historian tag that measures this parameter
    window: tuple[float, float] = (0.0, 1.0)   # fraction of the phase the limits apply over

    def contains(self, value: float) -> bool:
        return self.low <= value <= self.high

    @property
    def band(self) -> float:
        return self.high - self.low


@dataclass
class Phase:
    id: str
    name: str
    unit: str                     # equipment unit that executes it, e.g. BR2001
    duration_min: tuple[float, float]
    parameters: list[Parameter] = field(default_factory=list)

    def parameter(self, name: str) -> Parameter | None:
        return next((p for p in self.parameters if p.name == name), None)


@dataclass
class Operation:
    id: str
    name: str
    phases: list[Phase] = field(default_factory=list)


@dataclass
class UnitProcedure:
    id: str
    name: str
    unit: str
    operations: list[Operation] = field(default_factory=list)


@dataclass
class Recipe:
    id: str
    name: str
    version: str
    product: str
    unit_procedures: list[UnitProcedure] = field(default_factory=list)

    @property
    def phases(self) -> list[Phase]:
        return [p for up in self.unit_procedures for op in up.operations for p in op.phases]

    def phase(self, phase_id: str) -> Phase | None:
        return next((p for p in self.phases if p.id == phase_id), None)

    @property
    def total_duration_min(self) -> tuple[float, float]:
        lo = sum(p.duration_min[0] for p in self.phases)
        hi = sum(p.duration_min[1] for p in self.phases)
        return lo, hi


def load_recipe(path: Path) -> Recipe:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    try:
        ups = []
        for u in raw["unit_procedures"]:
            ops = []
            for o in u["operations"]:
                phases = []
                for p in o["phases"]:
                    params = []
                    for k, v in (p.get("parameters") or {}).items():
                        w = tuple(float(x) for x in v.get("window", (0.0, 1.0)))
                        params.append(Parameter(k, v["setpoint"], v["low"], v["high"],
                                                v.get("unit", ""), v.get("tag", ""), w))
                    phases.append(Phase(p["id"], p["name"], p.get("unit", u["unit"]),
                                        (float(p["duration_min"][0]), float(p["duration_min"][1])),
                                        params))
                ops.append(Operation(o["id"], o["name"], phases))
            ups.append(UnitProcedure(u["id"], u["name"], u["unit"], ops))
        return Recipe(raw["id"], raw["name"], str(raw["version"]), raw["product"], ups)
    except KeyError as e:
        raise RecipeError(f"{Path(path).name}: missing key {e}") from e


def validate(recipe: Recipe, equipment: dict[str, list[str]]) -> list[str]:
    """Check the recipe against the equipment register. Returns a list of findings.

    `equipment` maps a unit (BR2001) to the phase classes it can execute.
    """
    findings: list[str] = []
    seen: set[str] = set()
    if not recipe.phases:
        findings.append("recipe has no phases")
    for ph in recipe.phases:
        if ph.id in seen:
            findings.append(f"{ph.id}: duplicate phase id")
        seen.add(ph.id)
        if ph.unit not in equipment:
            findings.append(f"{ph.id}: unit {ph.unit} is not in the equipment register")
        elif ph.name not in equipment[ph.unit]:
            findings.append(f"{ph.id}: unit {ph.unit} cannot execute phase class '{ph.name}'")
        lo, hi = ph.duration_min
        if lo <= 0 or hi <= lo:
            findings.append(f"{ph.id}: duration window {lo}-{hi} min is not a valid range")
        if not ph.parameters:
            findings.append(f"{ph.id}: no critical process parameters defined")
        for p in ph.parameters:
            if p.low >= p.high:
                findings.append(f"{ph.id}.{p.name}: low limit {p.low} is not below high {p.high}")
            elif not p.contains(p.setpoint):
                findings.append(f"{ph.id}.{p.name}: setpoint {p.setpoint} outside limits "
                                f"{p.low}-{p.high} {p.unit}")
            if not p.unit:
                findings.append(f"{ph.id}.{p.name}: no engineering unit")
            if not p.tag:
                findings.append(f"{ph.id}.{p.name}: not linked to a historian tag")
            w0, w1 = p.window
            if not (0.0 <= w0 < w1 <= 1.0):
                findings.append(f"{ph.id}.{p.name}: enforcement window {p.window} is not within 0-1")
    return findings
