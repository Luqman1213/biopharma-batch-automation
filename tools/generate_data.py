"""Generate a reproducible set of batch records and an alarm log.

Five reference batches build the golden profile; two further batches carry faults that the
review must find: a temperature excursion during GROWTH, and a FEED phase that overruns.
"""
from __future__ import annotations

import csv
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parent.parent / "data"
STEP_S = 60
PHASES = [("PH-111", "CHARGE", 35), ("PH-112", "STERILISE", 55), ("PH-121", "INOCULATE", 25),
          ("PH-122", "GROWTH", 270), ("PH-123", "FEED", 195), ("PH-131", "HARVEST", 60)]
TAGS = ["BR2001_TIC101_PV", "BR2001_AIC102_PV", "BR2001_AIC103_PV", "BR2001_SIC104_PV",
        "BR2001_FIC105_PV", "BR2001_PT106_PV", "BR2001_WT107_PV"]


def _phase_profile(phase: str, n: int, rng: np.random.Generator) -> dict[str, np.ndarray]:
    t = np.linspace(0, 1, n)
    noise = lambda s: rng.normal(0, s, n)
    if phase == "CHARGE":
        return {"BR2001_TIC101_PV": 20 + 2 * t + noise(.08),
                "BR2001_AIC102_PV": 7.0 + noise(.02),
                "BR2001_AIC103_PV": 95 - 10 * t + noise(.6),
                "BR2001_SIC104_PV": 40 + noise(.7),
                "BR2001_FIC105_PV": np.zeros(n) + abs(noise(.01)),
                "BR2001_PT106_PV": 0.05 + noise(.005),
                "BR2001_WT107_PV": 1400 * np.clip(t / 0.85, 0, 1) + noise(3)}
    if phase == "STERILISE":
        ramp = np.clip(t / .3, 0, 1)
        cool = np.clip((t - .8) / .2, 0, 1)
        return {"BR2001_TIC101_PV": 22 + (121 - 22) * ramp - (121 - 40) * cool + noise(.25),
                "BR2001_AIC102_PV": 7.0 + noise(.03),
                "BR2001_AIC103_PV": 85 - 80 * ramp + noise(.8),
                "BR2001_SIC104_PV": 60 + noise(.9),
                "BR2001_FIC105_PV": np.zeros(n) + abs(noise(.01)),
                "BR2001_PT106_PV": 0.05 + 1.15 * ramp - 1.1 * cool + noise(.02),
                "BR2001_WT107_PV": 1400 + noise(2)}
    if phase == "INOCULATE":
        return {"BR2001_TIC101_PV": 37 + noise(.09),
                "BR2001_AIC102_PV": 7.02 + noise(.015),
                "BR2001_AIC103_PV": 92 - 45 * t + noise(1.2),
                "BR2001_SIC104_PV": 100 + 20 * t + noise(1.1),
                "BR2001_FIC105_PV": np.zeros(n) + abs(noise(.01)),
                "BR2001_PT106_PV": 0.12 + noise(.008),
                "BR2001_WT107_PV": 1400 + 60 * t + noise(2)}
    if phase == "GROWTH":
        return {"BR2001_TIC101_PV": 37 + .12 * np.sin(8 * np.pi * t) + noise(.06),
                "BR2001_AIC102_PV": 7.0 - .05 * t + .02 * np.sin(6 * np.pi * t) + noise(.012),
                "BR2001_AIC103_PV": 55 - 18 * t + 2 * np.sin(5 * np.pi * t) + noise(.9),
                "BR2001_SIC104_PV": 120 + 18 * t + noise(1.3),
                "BR2001_FIC105_PV": np.zeros(n) + abs(noise(.02)),
                "BR2001_PT106_PV": 0.12 + noise(.006),
                "BR2001_WT107_PV": 1460 + noise(2.5)}
    if phase == "FEED":
        return {"BR2001_TIC101_PV": 36.5 + noise(.07),
                "BR2001_AIC102_PV": 6.95 + .03 * np.sin(4 * np.pi * t) + noise(.013),
                "BR2001_AIC103_PV": 40 - 6 * t + 3 * np.sin(7 * np.pi * t) + noise(1.1),
                "BR2001_SIC104_PV": 140 + noise(1.4),
                "BR2001_FIC105_PV": 9 + 1.5 * np.sin(3 * np.pi * t) + noise(.25),
                "BR2001_PT106_PV": 0.12 + noise(.006),
                "BR2001_WT107_PV": 1460 + 290 * t + noise(3)}
    ramp = np.clip(t / .4, 0, 1)
    return {"BR2001_TIC101_PV": 36 - 18 * ramp + noise(.15),
            "BR2001_AIC102_PV": 6.93 + noise(.02),
            "BR2001_AIC103_PV": 30 + 20 * t + noise(1.5),
            "BR2001_SIC104_PV": 140 - 100 * ramp + noise(1.6),
            "BR2001_FIC105_PV": np.zeros(n) + abs(noise(.02)),
            "BR2001_PT106_PV": 0.12 - .07 * ramp + noise(.006),
            "BR2001_WT107_PV": 1750 - 1050 * t + noise(6)}


def write_batch(batch_id: str, start: datetime, rng: np.random.Generator, fault: str = "") -> Path:
    rows = []
    ts = start
    for pid, name, nominal in PHASES:
        n = int(nominal * rng.normal(1.0, 0.03))
        if fault == "long-feed" and name == "FEED":
            n = 265                                   # overruns the 150-240 min window
        prof = _phase_profile(name, n, rng)
        if fault == "temp-excursion" and name == "GROWTH":
            lo, hi = int(n * 0.55), int(n * 0.72)     # jacket control upset
            prof["BR2001_TIC101_PV"][lo:hi] += np.linspace(0, 1.4, hi - lo)
        for i in range(n):
            rows.append({"timestamp": ts.isoformat(sep=" "), "batch_id": batch_id, "unit": "BR2001",
                         "phase": pid, **{t: round(float(prof[t][i]), 3) for t in TAGS}})
            ts += timedelta(seconds=STEP_S)
    path = OUT / "batches" / f"{batch_id}.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return path


def write_alarms(start: datetime, rng: np.random.Generator) -> Path:
    rows = []

    def add(ts, tag, priority, state, text):
        ts = ts.replace(microsecond=0)
        rows.append({"timestamp": ts.isoformat(sep=" "), "tag": tag, "priority": priority,
                     "state": state, "description": text})

    # Background: a handful of ordinary alarms over the batch.
    for k in range(14):
        ts = start + timedelta(minutes=float(rng.uniform(0, 640)))
        tag = rng.choice(["BR2001_AIC103_PV", "BR2001_PT106_PV", "BR2001_WT107_PV"])
        add(ts, str(tag), "low", "ACT", "process deviation")
        add(ts + timedelta(minutes=float(rng.uniform(1, 6))), str(tag), "low", "RTN", "returned to normal")

    # Flood at the inoculation transfer: the classic console overload.
    flood_start = start + timedelta(minutes=95)
    for k in range(24):
        ts = flood_start + timedelta(seconds=12 * k)
        tag = ["BR2001_AIC103_PV", "BR2001_SIC104_PV", "BR2001_FIC105_PV", "BR2001_WT107_PV",
               "BR2001_TIC101_PV", "CF3010_FIC201_PV"][k % 6]
        add(ts, tag, "medium" if k % 3 else "high", "ACT", "transfer sequence deviation")
        add(ts + timedelta(seconds=40), tag, "medium" if k % 3 else "high", "RTN", "returned to normal")

    # Chattering level switch: a deadband problem, not a process problem.
    chat = start + timedelta(minutes=300)
    for k in range(26):
        ts = chat + timedelta(seconds=9 * k)
        add(ts, "BR2001_AIC102_PV", "low", "ACT" if k % 2 == 0 else "RTN", "pH near alarm limit")

    # Standing alarm nobody cleared.
    add(start + timedelta(minutes=40), "CF3010_SIC202_PV", "low", "ACT", "centrifuge not available")

    rows.sort(key=lambda r: r["timestamp"])
    path = OUT / "alarms.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["timestamp", "tag", "priority", "state", "description"])
        w.writeheader()
        w.writerows(rows)
    return path


def main() -> None:
    (OUT / "batches").mkdir(parents=True, exist_ok=True)
    for p in (OUT / "batches").glob("*.csv"):
        p.unlink()
    rng = np.random.default_rng(42)
    day = datetime(2026, 11, 2, 6, 0)
    for i in range(5):
        write_batch(f"B2026-{101 + i}", day + timedelta(days=2 * i), rng)
    write_batch("B2026-201", day + timedelta(days=12), rng, fault="temp-excursion")
    write_batch("B2026-202", day + timedelta(days=14), rng, fault="long-feed")
    write_alarms(day + timedelta(days=12), rng)
    print(f"wrote {len(list((OUT / 'batches').glob('*.csv')))} batches and an alarm log to {OUT}")


if __name__ == "__main__":
    main()
