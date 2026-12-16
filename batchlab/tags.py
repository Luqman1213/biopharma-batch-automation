"""Tag naming standard: validate, explain and repair control-system tag names.

Convention (ISA-5.1 instrument letters, plant-wide):

    <UNIT>_<FUNCTION><LOOP>_<ATTRIBUTE>        BR2001_TIC101_PV

    UNIT       2-3 letters + 4 digits   BR2001, CF3010
    FUNCTION   2-4 ISA-5.1 letters      TIC (temperature indicating controller), PT, FIC, AIC
    LOOP       3 digits                 101
    ATTRIBUTE  PV, SP, OP, MODE, ALM, CMD, STS

Standardised names are what make a historian query, an alarm database and a batch report
line up without a translation table per site. This module is the gate that keeps them that way.
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

# ISA-5.1: first letter = measured variable, following letters = function.
MEASURED = {
    "A": "analysis", "C": "conductivity", "D": "density", "F": "flow", "L": "level",
    "P": "pressure", "Q": "quantity", "S": "speed", "T": "temperature", "W": "weight",
    "Z": "position",
}
FUNCTION = {
    "I": "indicator", "C": "controller", "T": "transmitter", "V": "valve", "S": "switch",
    "E": "element", "R": "recorder", "A": "alarm", "Y": "relay/compute",
}
ATTRIBUTES = {"PV", "SP", "OP", "MODE", "ALM", "CMD", "STS"}

TAG_RE = re.compile(r"^(?P<unit>[A-Z]{2,3}\d{4})_(?P<func>[A-Z]{2,4})(?P<loop>\d{3})_(?P<attr>[A-Z]+)$")


@dataclass
class Finding:
    tag: str
    rule: str
    message: str
    suggestion: str = ""

    def __str__(self) -> str:
        fix = f"  -> {self.suggestion}" if self.suggestion else ""
        return f"{self.tag}: [{self.rule}] {self.message}{fix}"


def describe(tag: str) -> str:
    """Plain-language expansion of a conforming tag, for the documentation."""
    m = TAG_RE.match(tag)
    if not m:
        return "non-conforming tag"
    f = m["func"]
    words = [MEASURED.get(f[0], f"unknown variable '{f[0]}'")]
    words += [FUNCTION.get(c, f"unknown function '{c}'") for c in f[1:]]
    attr = {"PV": "process value", "SP": "setpoint", "OP": "controller output",
            "MODE": "loop mode", "ALM": "alarm", "CMD": "command", "STS": "status"}[m["attr"]] \
        if m["attr"] in ATTRIBUTES else m["attr"]
    return f"{' '.join(words)} {m['loop']} on {m['unit']} - {attr}"


def _repair(tag: str) -> str:
    """Best-effort normalisation: upper case, separators to underscore, collapse repeats."""
    t = re.sub(r"[\s.\-/]+", "_", tag.strip().upper())
    t = re.sub(r"_+", "_", t).strip("_")
    m = re.match(r"^([A-Z]{2,3})(\d{4})_?([A-Z]{2,4})_?(\d{1,3})_?([A-Z]*)$", t)
    if m:
        unit, num, func, loop, attr = m.groups()
        return f"{unit}{num}_{func}{int(loop):03d}_{attr or 'PV'}"
    return t


def check_tag(tag: str, units: set[str] | None = None) -> list[Finding]:
    findings: list[Finding] = []
    if tag != tag.strip() or tag != tag.upper():
        findings.append(Finding(tag, "case", "tag must be upper case without padding", _repair(tag)))
    m = TAG_RE.match(tag.strip().upper())
    if not m:
        findings.append(Finding(tag, "format", "does not match <UNIT>_<FUNC><LOOP>_<ATTR>", _repair(tag)))
        return findings
    if m["func"][0] not in MEASURED:
        findings.append(Finding(tag, "isa-5.1", f"'{m['func'][0]}' is not an ISA-5.1 measured variable"))
    for c in m["func"][1:]:
        if c not in FUNCTION:
            findings.append(Finding(tag, "isa-5.1", f"'{c}' is not an ISA-5.1 function letter"))
    if m["attr"] not in ATTRIBUTES:
        findings.append(Finding(tag, "attribute", f"'{m['attr']}' is not an allowed attribute",
                                f"{m['unit']}_{m['func']}{m['loop']}_PV"))
    if units is not None and m["unit"] not in units:
        findings.append(Finding(tag, "register", f"unit {m['unit']} is not in the equipment register"))
    return findings


def load_register(path: Path) -> list[dict]:
    with Path(path).open(newline="", encoding="utf-8-sig") as f:
        return [{k.strip(): (v or "").strip() for k, v in row.items()} for row in csv.DictReader(f)]


def audit(register: list[dict], units: set[str] | None = None) -> tuple[list[Finding], list[Finding]]:
    """Returns (findings, duplicates). A duplicate is two register rows for one tag."""
    findings: list[Finding] = []
    seen: dict[str, str] = {}
    duplicates: list[Finding] = []
    for row in register:
        tag = row["tag"]
        findings += check_tag(tag, units)
        key = tag.strip().upper()
        if key in seen:
            duplicates.append(Finding(tag, "duplicate", f"already defined as '{seen[key]}'"))
        else:
            seen[key] = tag
    return findings, duplicates


def conformance(register: list[dict], units: set[str] | None = None) -> float:
    bad = {f.tag for f in audit(register, units)[0]}
    return round(100 * (1 - len(bad) / len(register)), 1) if register else 100.0
