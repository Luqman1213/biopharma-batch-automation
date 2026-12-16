"""Review by exception: check a batch against its recipe and report only what deviated.

Reviewing every page of a batch record by hand is the slow step in release. Review by
exception checks the record automatically and puts a human on the exceptions only.
"""
from __future__ import annotations

from dataclasses import dataclass

from .golden import GoldenModel
from .historian import Batch
from .s88 import Recipe

SEVERITY_ORDER = {"critical": 0, "major": 1, "minor": 2}


@dataclass
class Deviation:
    severity: str            # critical | major | minor
    kind: str                # cpp-excursion | phase-duration | missing-data | golden-band
    phase: str
    detail: str

    def __str__(self) -> str:
        return f"[{self.severity}] {self.kind} in {self.phase}: {self.detail}"


def _tag_for(parameter, batch: Batch) -> str | None:
    """A recipe parameter carries the historian tag it is measured by; fall back to the name."""
    if getattr(parameter, "tag", "") and parameter.tag in batch.tags:
        return parameter.tag
    name = getattr(parameter, "name", parameter)
    return next((t for t in batch.tags if name.lower() in t.lower()), None)


def check_parameters(batch: Batch, recipe: Recipe) -> list[Deviation]:
    out = []
    for phase in recipe.phases:
        if phase.id not in batch.phases:
            out.append(Deviation("critical", "missing-data", phase.id,
                                 "phase is in the recipe but not in the batch record"))
            continue
        window = batch.phase_slice(phase.id)
        for p in phase.parameters:
            tag = _tag_for(p, batch)
            if tag is None:
                out.append(Deviation("major", "missing-data", phase.id,
                                     f"no historian tag found for parameter '{p.name}'"))
                continue
            w0, w1 = getattr(p, "window", (0.0, 1.0))
            n = len(window)
            series = window[tag].iloc[int(n * w0):max(int(n * w1), int(n * w0) + 1)].dropna()
            if series.empty:
                out.append(Deviation("major", "missing-data", phase.id, f"{tag} has no samples"))
                continue
            below, above = series < p.low, series > p.high
            n_out = int(below.sum() + above.sum())
            if n_out:
                worst = float(series.min() if below.sum() >= above.sum() else series.max())
                pct = 100 * n_out / len(series)
                sev = "critical" if pct > 5 else "major"
                where = "the phase" if (w0, w1) == (0.0, 1.0) else \
                    f"the {w0:.0%}-{w1:.0%} hold window"
                out.append(Deviation(sev, "cpp-excursion", phase.id,
                                     f"{tag} outside {p.low}-{p.high} {p.unit} for {n_out} samples "
                                     f"({pct:.1f}% of {where}), worst {worst:.3g} {p.unit}"))
    return out


def check_durations(batch: Batch, recipe: Recipe) -> list[Deviation]:
    out = []
    actual = batch.phase_durations()
    for phase in recipe.phases:
        if phase.id not in actual:
            continue
        lo, hi = phase.duration_min
        d = actual[phase.id]
        if d < lo or d > hi:
            out.append(Deviation("major", "phase-duration", phase.id,
                                 f"ran {d:.1f} min against a window of {lo:.0f}-{hi:.0f} min"))
    return out


def review(batch: Batch, recipe: Recipe, golden: GoldenModel | None = None) -> list[Deviation]:
    out = check_parameters(batch, recipe) + check_durations(batch, recipe)
    if golden is not None:
        for e in golden.compare(batch):
            sev = "major" if e.max_sigma >= 6 else "minor"
            out.append(Deviation(sev, "golden-band", e.phase, str(e)))
    return sorted(out, key=lambda d: (SEVERITY_ORDER[d.severity], d.phase))


def disposition(deviations: list[Deviation]) -> str:
    """What the batch record review concludes."""
    if any(d.severity == "critical" for d in deviations):
        return "REJECT - quality review required before disposition"
    if any(d.severity == "major" for d in deviations):
        return "HOLD - deviation report required"
    if deviations:
        return "RELEASE with comment"
    return "RELEASE - no exceptions"
