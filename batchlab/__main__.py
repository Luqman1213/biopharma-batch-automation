"""CLI.

    python -m batchlab tags                      audit the tag register against the naming standard
    python -m batchlab recipe                    validate the master recipe against the equipment
    python -m batchlab alarms                    ISA-18.2 alarm rationalisation
    python -m batchlab review B2026-201          review one batch by exception
    python -m batchlab report B2026-201          write the HTML and Markdown batch report
    python -m batchlab all                       everything, as a release-review run
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from batchlab import alarms as alarm_mod           # noqa: E402
from batchlab import golden as golden_mod          # noqa: E402
from batchlab import tags as tag_mod               # noqa: E402
from batchlab.historian import load_batch, load_batches  # noqa: E402
from batchlab.report import ReportInput, batch_report_html, batch_report_markdown  # noqa: E402
from batchlab.review import disposition, review    # noqa: E402
from batchlab.s88 import load_recipe, validate     # noqa: E402

DATA = ROOT / "data"
BUILD = ROOT / "build"
REFERENCE = ["B2026-101", "B2026-102", "B2026-103", "B2026-104", "B2026-105"]
EQUIPMENT = {
    "BR2001": ["CHARGE", "STERILISE", "INOCULATE", "GROWTH", "FEED", "HARVEST"],
    "CF3010": ["CLARIFY", "TRANSFER"],
}


def _recipe():
    return load_recipe(DATA / "recipe_mab_2000L.yaml")


def _register():
    return tag_mod.load_register(DATA / "tag_register.csv")


def cmd_tags() -> int:
    reg = _register()
    findings, dupes = tag_mod.audit(reg, units=set(EQUIPMENT))
    print(f"Tag register: {len(reg)} entries, {tag_mod.conformance(reg, set(EQUIPMENT))}% conforming\n")
    for f in findings + dupes:
        print(f"  {f}")
    print(f"\n{len(findings)} naming finding(s), {len(dupes)} duplicate(s)")
    return 1 if findings or dupes else 0


def cmd_recipe() -> int:
    r = _recipe()
    lo, hi = r.total_duration_min
    print(f"{r.name}  [{r.id} v{r.version}]")
    print(f"  {len(r.unit_procedures)} unit procedure(s), {len(r.phases)} phases, "
          f"nominal duration {lo / 60:.1f}-{hi / 60:.1f} h")
    findings = validate(r, EQUIPMENT)
    for f in findings:
        print(f"  finding: {f}")
    print(f"  {len(findings)} finding(s)")
    return 1 if findings else 0


def cmd_alarms() -> int:
    s = alarm_mod.summary(alarm_mod.load_alarms(DATA / "alarms.csv"))
    print(f"Alarm rationalisation (ISA-18.2)\n"
          f"  activations        {s['activations']} across {s['unique_tags']} tags\n"
          f"  rate               {s['rate_per_10min']} per 10 min  -> {s['band']}\n"
          f"  flood periods      {len(s['floods'])}\n"
          f"  chattering tags    {len(s['chattering'])}\n"
          f"  top 10 share       {s['top10_share_%']}%\n"
          f"  standing alarms    {len(s['stale'])}")
    if len(s["bad_actors"]):
        print("\n  bad actors:")
        for tag, row in s["bad_actors"].iterrows():
            print(f"    {tag:<20} {row.activations:>4} activations  {row['share_%']:>5}%  "
                  f"{tag_mod.describe(tag)}")
    for f in s["floods"]:
        print(f"  flood: {f}")
    for tag, n in s["chattering"].items():
        print(f"  chattering: {tag} ({n} transitions in the worst minute) - review deadband")
    return 0


def _golden():
    return golden_mod.build([load_batch(DATA / "batches" / f"{b}.csv") for b in REFERENCE])


def cmd_review(batch_id: str) -> int:
    batch = load_batch(DATA / "batches" / f"{batch_id}.csv")
    devs = review(batch, _recipe(), _golden())
    print(f"Batch {batch_id}: {disposition(devs)}")
    for d in devs:
        print(f"  {d}")
    return 1 if any(d.severity == "critical" for d in devs) else 0


def cmd_report(batch_id: str) -> int:
    BUILD.mkdir(exist_ok=True)
    batch = load_batch(DATA / "batches" / f"{batch_id}.csv")
    recipe = _recipe()
    g = _golden()
    reg = _register()
    findings, dupes = tag_mod.audit(reg, units=set(EQUIPMENT))
    r = ReportInput(batch, recipe, review(batch, recipe, g),
                    alarm_mod.summary(alarm_mod.load_alarms(DATA / "alarms.csv")),
                    findings + dupes, reg, g)
    (BUILD / f"batch_report_{batch_id}.html").write_text(batch_report_html(r), encoding="utf-8")
    (BUILD / f"batch_report_{batch_id}.md").write_text(batch_report_markdown(r), encoding="utf-8")
    print(f"wrote build/batch_report_{batch_id}.html and .md  ({disposition(r.deviations)})")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="batchlab")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("tags")
    sub.add_parser("recipe")
    sub.add_parser("alarms")
    for name in ("review", "report"):
        p = sub.add_parser(name)
        p.add_argument("batch", nargs="?", default="B2026-201")
    sub.add_parser("all")
    a = ap.parse_args(argv)

    if a.cmd == "all":
        rc = 0
        for fn, title in ((cmd_recipe, "RECIPE"), (cmd_tags, "TAGS"), (cmd_alarms, "ALARMS")):
            print(f"\n=== {title} " + "=" * (60 - len(title)))
            fn()
        for b in ("B2026-101", "B2026-201", "B2026-202"):
            print(f"\n=== REVIEW {b} " + "=" * (53 - len(b)))
            cmd_review(b)
            cmd_report(b)
        return rc
    return {"tags": cmd_tags, "recipe": cmd_recipe, "alarms": cmd_alarms,
            "review": lambda: cmd_review(a.batch), "report": lambda: cmd_report(a.batch)}[a.cmd]()


if __name__ == "__main__":
    raise SystemExit(main())
