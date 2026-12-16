"""Load process historian exports and align them to the S88 phase structure."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd


class HistorianError(ValueError):
    pass


REQUIRED = {"timestamp", "phase"}


@dataclass
class Batch:
    batch_id: str
    data: pd.DataFrame          # index: timestamp; columns: phase + one per tag
    unit: str = ""

    @property
    def tags(self) -> list[str]:
        return [c for c in self.data.columns if c != "phase"]

    @property
    def phases(self) -> list[str]:
        seen, out = set(), []
        for p in self.data["phase"]:
            if p not in seen:
                seen.add(p)
                out.append(p)
        return out

    def phase_slice(self, phase: str) -> pd.DataFrame:
        return self.data[self.data["phase"] == phase]

    def phase_durations(self) -> dict[str, float]:
        """Minutes spent in each phase, from first to last sample plus one interval."""
        step = self.sample_interval_s / 60
        return {p: round(len(self.phase_slice(p)) * step, 2) for p in self.phases}

    @property
    def sample_interval_s(self) -> float:
        if len(self.data) < 2:
            return 0.0
        return float(pd.Series(self.data.index).diff().dropna().median().total_seconds())

    @property
    def duration_min(self) -> float:
        return round((self.data.index[-1] - self.data.index[0]).total_seconds() / 60, 2)


def load_batch(path: Path) -> Batch:
    df = pd.read_csv(path)
    df.columns = [c.strip() for c in df.columns]
    missing = REQUIRED - set(df.columns)
    if missing:
        raise HistorianError(f"{Path(path).name}: missing column(s) {sorted(missing)}")
    df["timestamp"] = pd.to_datetime(df["timestamp"], format="ISO8601")
    if not df["timestamp"].is_monotonic_increasing:
        raise HistorianError(f"{Path(path).name}: timestamps are not in order")
    df = df.set_index("timestamp")
    batch_id = df.pop("batch_id").iloc[0] if "batch_id" in df.columns else Path(path).stem
    unit = df.pop("unit").iloc[0] if "unit" in df.columns else ""
    for c in df.columns:
        if c != "phase":
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return Batch(str(batch_id), df, str(unit))


def load_batches(folder: Path) -> list[Batch]:
    return [load_batch(p) for p in sorted(Path(folder).glob("*.csv"))]


def resample(batch: Batch, rule: str = "1min") -> pd.DataFrame:
    """Down-sample numeric tags by mean, keeping the phase that dominates each window."""
    num = batch.data.drop(columns=["phase"]).resample(rule).mean()
    phase = batch.data["phase"].resample(rule).agg(lambda s: s.mode().iloc[0] if len(s) else None)
    return num.join(phase)
