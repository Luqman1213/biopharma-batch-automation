"""Golden-batch profiles: what a good run looks like, and how far a new run strays.

For every (phase, tag) pair the reference batches give a mean and a standard deviation of
the phase-normalised trajectory. A new batch is scored against that envelope. This is the
cheap version of multivariate batch monitoring: no model to maintain, and an operator can
read the result without training.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .historian import Batch

POINTS = 50          # each phase is resampled onto this many normalised points


def _profile(batch: Batch, phase: str, tag: str) -> np.ndarray | None:
    s = batch.phase_slice(phase)[tag].to_numpy(dtype=float)
    s = s[~np.isnan(s)]
    if s.size < 2:
        return None
    return np.interp(np.linspace(0, 1, POINTS), np.linspace(0, 1, s.size), s)


@dataclass
class GoldenProfile:
    phase: str
    tag: str
    mean: np.ndarray
    sd: np.ndarray
    n_batches: int

    @property
    def sd_floor(self) -> float:
        """Five reference batches estimate sigma poorly, and a quiet signal estimates it as ~0.

        The floor is the larger of the typical scatter and 2% of the trajectory's own range, so a
        flat tag cannot produce a hair-thin band that every later batch falls outside of.
        """
        span = float(np.ptp(self.mean))
        return max(float(np.median(self.sd)), 0.02 * span, 1e-9)

    def band(self, k: float = 4.0) -> tuple[np.ndarray, np.ndarray]:
        sd = np.maximum(self.sd, self.sd_floor)
        return self.mean - k * sd, self.mean + k * sd


@dataclass
class Excursion:
    phase: str
    tag: str
    max_sigma: float
    fraction_outside: float
    peak_value: float
    expected: float

    def __str__(self) -> str:
        return (f"{self.tag}: {self.fraction_outside:.0%} of the phase outside the golden band, "
                f"worst point {self.peak_value:.4g} against an expected {self.expected:.4g} "
                f"({self.max_sigma:.1f} sigma)")


@dataclass
class GoldenModel:
    profiles: dict[tuple[str, str], GoldenProfile] = field(default_factory=dict)

    def compare(self, batch: Batch, k: float = 4.0, min_fraction: float = 0.12) -> list[Excursion]:
        out = []
        for (phase, tag), prof in self.profiles.items():
            actual = _profile(batch, phase, tag)
            if actual is None:
                continue
            lo, hi = prof.band(k)
            sd = np.maximum(prof.sd, prof.sd_floor)
            sigma = np.abs(actual - prof.mean) / sd
            outside = (actual < lo) | (actual > hi)
            frac = float(outside.mean())
            if frac >= min_fraction:
                i = int(np.argmax(sigma))
                out.append(Excursion(phase, tag, float(sigma[i]), frac,
                                     float(actual[i]), float(prof.mean[i])))
        return sorted(out, key=lambda e: -e.max_sigma)


def build(batches: list[Batch], tags: list[str] | None = None) -> GoldenModel:
    if len(batches) < 2:
        raise ValueError("a golden profile needs at least two reference batches")
    model = GoldenModel()
    tags = tags or batches[0].tags
    phases = batches[0].phases
    for phase in phases:
        for tag in tags:
            curves = [c for b in batches if (c := _profile(b, phase, tag)) is not None]
            if len(curves) < 2:
                continue
            stack = np.vstack(curves)
            model.profiles[(phase, tag)] = GoldenProfile(phase, tag, stack.mean(0), stack.std(0, ddof=1),
                                                         len(curves))
    return model
