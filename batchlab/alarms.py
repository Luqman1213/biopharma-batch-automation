"""Alarm rationalisation to ISA-18.2.

The standard's performance targets for an operator console:

    average alarm rate      <= 1 per 10 minutes   (acceptable), <= 2 per 10 min (maximum manageable)
    alarm flood             > 10 alarms in 10 minutes
    chattering alarm        >= 3 transitions in 1 minute
    bad actors              the few tags that produce most of the load

A console that floods during every batch transfer is the normal starting point, and the top
ten bad actors are usually most of the problem.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

ACCEPTABLE_PER_10MIN = 1.0
MAX_MANAGEABLE_PER_10MIN = 2.0
FLOOD_PER_10MIN = 10
CHATTER_TRANSITIONS_PER_MIN = 3
REQUIRED = {"timestamp", "tag", "priority", "state"}


class AlarmError(ValueError):
    pass


def load_alarms(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    df.columns = [c.strip().lower() for c in df.columns]
    missing = REQUIRED - set(df.columns)
    if missing:
        raise AlarmError(f"{Path(path).name}: missing column(s) {sorted(missing)}")
    df["timestamp"] = pd.to_datetime(df["timestamp"], format="ISO8601")
    df["priority"] = df["priority"].str.strip().str.lower()
    df["state"] = df["state"].str.strip().str.upper()
    return df.sort_values("timestamp").reset_index(drop=True)


@dataclass
class Flood:
    start: pd.Timestamp
    end: pd.Timestamp
    count: int

    def __str__(self) -> str:
        return f"{self.start:%Y-%m-%d %H:%M} - {self.end:%H:%M}: {self.count} alarms"


def activations(df: pd.DataFrame) -> pd.DataFrame:
    return df[df["state"] == "ACT"]


def rate_per_10min(df: pd.DataFrame) -> float:
    act = activations(df)
    if act.empty:
        return 0.0
    span = (act["timestamp"].iloc[-1] - act["timestamp"].iloc[0]).total_seconds() / 600
    return round(len(act) / span, 2) if span > 0 else float(len(act))


def performance_band(rate: float) -> str:
    if rate <= ACCEPTABLE_PER_10MIN:
        return "acceptable"
    if rate <= MAX_MANAGEABLE_PER_10MIN:
        return "maximum manageable"
    return "overloaded"


def floods(df: pd.DataFrame, threshold: int = FLOOD_PER_10MIN) -> list[Flood]:
    act = activations(df).set_index("timestamp")
    if act.empty:
        return []
    counts = act["tag"].resample("10min").count()
    return [Flood(ts, ts + pd.Timedelta(minutes=10), int(n)) for ts, n in counts.items() if n > threshold]


def chattering(df: pd.DataFrame, transitions: int = CHATTER_TRANSITIONS_PER_MIN) -> pd.Series:
    """Tags that transition at least `transitions` times inside any one minute."""
    out = {}
    for tag, g in df.groupby("tag"):
        per_min = g.set_index("timestamp")["state"].resample("1min").count()
        worst = int(per_min.max()) if len(per_min) else 0
        if worst >= transitions:
            out[tag] = worst
    return pd.Series(out, dtype="int64").sort_values(ascending=False)


def bad_actors(df: pd.DataFrame, top: int = 10) -> pd.DataFrame:
    act = activations(df)
    counts = act.groupby("tag").agg(activations=("tag", "size"),
                                    priority=("priority", lambda s: s.mode().iloc[0]))
    counts["share_%"] = (100 * counts["activations"] / len(act)).round(1)
    return counts.sort_values("activations", ascending=False).head(top)


def stale(df: pd.DataFrame, hours: float = 8) -> pd.DataFrame:
    """Alarms that went active and never cleared within the log window."""
    last = df.sort_values("timestamp").groupby("tag").last()
    end = df["timestamp"].max()
    still_on = last[last["state"] == "ACT"].copy()
    still_on["standing_hours"] = ((end - still_on["timestamp"]).dt.total_seconds() / 3600).round(1)
    return still_on[still_on["standing_hours"] >= hours][["priority", "standing_hours"]]


def priority_distribution(df: pd.DataFrame) -> pd.Series:
    """EEMUA 191 / ISA-18.2 guidance: roughly 80% low, 15% medium, 5% high."""
    act = activations(df)
    return (100 * act["priority"].value_counts() / len(act)).round(1) if len(act) else pd.Series(dtype=float)


def summary(df: pd.DataFrame) -> dict:
    rate = rate_per_10min(df)
    actors = bad_actors(df)
    return {
        "activations": int(len(activations(df))),
        "unique_tags": int(activations(df)["tag"].nunique()),
        "rate_per_10min": rate,
        "band": performance_band(rate),
        "floods": floods(df),
        "chattering": chattering(df),
        "bad_actors": actors,
        "top10_share_%": round(float(actors["share_%"].sum()), 1) if len(actors) else 0.0,
        "stale": stale(df),
        "priority_%": priority_distribution(df),
    }
