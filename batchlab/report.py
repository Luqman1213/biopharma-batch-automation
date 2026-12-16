"""Generate the technical documentation: batch report, tag register, alarm rationalisation."""
from __future__ import annotations

import base64
import html
import io
from dataclasses import dataclass
from datetime import datetime, timezone

import pandas as pd

from . import alarms as alarm_mod
from .golden import GoldenModel
from .historian import Batch
from .review import Deviation, disposition
from .s88 import Recipe
from .tags import Finding, describe

CSS = """
body{font:14px/1.5 system-ui,-apple-system,Segoe UI,sans-serif;margin:0;color:#14202b;background:#fff}
.wrap{max-width:1040px;margin:0 auto;padding:32px 24px 64px}
h1{font-size:22px;margin:0 0 4px} h2{font-size:16px;margin:34px 0 10px;
  border-bottom:1px solid #d8dee4;padding-bottom:6px;text-transform:uppercase;letter-spacing:.06em}
.sub{color:#5b6b7a;margin-bottom:6px}
table{border-collapse:collapse;width:100%;margin:10px 0 4px;font-size:13px}
th,td{border-bottom:1px solid #e6eaee;padding:6px 9px;text-align:left;vertical-align:top}
th{background:#f4f6f8;font-weight:600;font-size:11px;text-transform:uppercase;letter-spacing:.05em}
td.num{text-align:right;font-variant-numeric:tabular-nums}
.kpi{display:flex;gap:12px;flex-wrap:wrap;margin:14px 0}
.kpi div{border:1px solid #d8dee4;border-radius:6px;padding:10px 14px;min-width:132px}
.kpi b{display:block;font-size:20px;font-variant-numeric:tabular-nums}
.kpi span{color:#5b6b7a;font-size:11px;text-transform:uppercase;letter-spacing:.05em}
.sev-critical{color:#8b1a1a;font-weight:600}.sev-major{color:#8a5200;font-weight:600}
.sev-minor{color:#44525f}
.verdict{padding:10px 14px;border-radius:6px;font-weight:600;display:inline-block;margin:6px 0 2px}
.ok{background:#e9f4ec;color:#1d5b2c}.hold{background:#fdf3e2;color:#7a4b00}
.reject{background:#fbeaea;color:#8b1a1a}
code{font-size:12px;background:#f4f6f8;padding:1px 4px;border-radius:3px}
.foot{margin-top:40px;color:#7a8794;font-size:11px;border-top:1px solid #e6eaee;padding-top:10px}
img{max-width:100%;border:1px solid #e6eaee;border-radius:4px}
"""


def _h(x) -> str:
    return html.escape(str(x))


def _table(rows: list[list], header: list[str], numeric: set[int] = frozenset()) -> str:
    head = "".join(f"<th>{_h(c)}</th>" for c in header)
    body = "".join(
        "<tr>" + "".join(
            f'<td class="num">{_h(c)}</td>' if i in numeric else f"<td>{_h(c)}</td>"
            for i, c in enumerate(r)) + "</tr>"
        for r in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _trend_png(batch: Batch, golden: GoldenModel | None, tags: list[str]) -> str:
    """Trend chart as an inline PNG, so the report is a single self-contained file."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return ""
    tags = [t for t in tags if t in batch.tags][:4]
    if not tags:
        return ""
    fig, axes = plt.subplots(len(tags), 1, figsize=(9, 1.9 * len(tags)), sharex=True)
    axes = [axes] if len(tags) == 1 else list(axes)
    t0 = batch.data.index[0]
    minutes = (batch.data.index - t0).total_seconds() / 60
    for ax, tag in zip(axes, tags):
        ax.plot(minutes, batch.data[tag], lw=1.0, color="#14202b")
        ax.set_ylabel(tag, fontsize=8)
        ax.tick_params(labelsize=8)
        ax.grid(alpha=.25, lw=.5)
        start = 0.0
        for phase, dur in batch.phase_durations().items():
            start += dur
            ax.axvline(start, color="#9aa7b2", lw=.7, ls=":")
    axes[-1].set_xlabel("minutes from batch start", fontsize=8)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110)
    plt.close(fig)
    return f'<img alt="batch trends" src="data:image/png;base64,{base64.b64encode(buf.getvalue()).decode()}">'


@dataclass
class ReportInput:
    batch: Batch
    recipe: Recipe
    deviations: list[Deviation]
    alarm_summary: dict | None = None
    tag_findings: list[Finding] | None = None
    tag_register: list[dict] | None = None
    golden: GoldenModel | None = None


def batch_report_html(r: ReportInput) -> str:
    b, rec = r.batch, r.recipe
    verdict = disposition(r.deviations)
    cls = "ok" if verdict.startswith("RELEASE") else ("hold" if verdict.startswith("HOLD") else "reject")
    parts = [f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>",
             f"<title>Batch report {_h(b.batch_id)}</title><style>{CSS}</style></head><body><div class='wrap'>",
             f"<h1>Batch report {_h(b.batch_id)}</h1>",
             f"<div class='sub'>{_h(rec.product)} &middot; recipe {_h(rec.id)} v{_h(rec.version)} "
             f"&middot; unit {_h(b.unit or '-')} &middot; "
             f"{b.data.index[0]:%Y-%m-%d %H:%M} to {b.data.index[-1]:%Y-%m-%d %H:%M}</div>",
             f"<div class='verdict {cls}'>{_h(verdict)}</div>"]

    crit = sum(d.severity == "critical" for d in r.deviations)
    maj = sum(d.severity == "major" for d in r.deviations)
    parts.append("<div class='kpi'>"
                 f"<div><b>{b.duration_min:.0f}</b><span>minutes</span></div>"
                 f"<div><b>{len(b.phases)}</b><span>phases</span></div>"
                 f"<div><b>{len(b.tags)}</b><span>tags</span></div>"
                 f"<div><b>{crit}</b><span>critical dev.</span></div>"
                 f"<div><b>{maj}</b><span>major dev.</span></div>"
                 f"<div><b>{b.sample_interval_s:.0f}s</b><span>sample rate</span></div></div>")

    parts.append("<h2>Exceptions</h2>")
    if r.deviations:
        parts.append(_table([[d.severity, d.kind, d.phase, d.detail] for d in r.deviations],
                            ["Severity", "Type", "Phase", "Detail"]))
        parts[-1] = parts[-1].replace("<td>critical</td>", "<td class='sev-critical'>critical</td>") \
                             .replace("<td>major</td>", "<td class='sev-major'>major</td>") \
                             .replace("<td>minor</td>", "<td class='sev-minor'>minor</td>")
    else:
        parts.append("<p>No exceptions. Every critical process parameter stayed inside its "
                     "recipe limits and every phase ran inside its duration window.</p>")

    parts.append("<h2>Phase execution</h2>")
    actual = b.phase_durations()
    rows = []
    for ph in rec.phases:
        lo, hi = ph.duration_min
        d = actual.get(ph.id)
        rows.append([ph.id, ph.name, ph.unit, f"{lo:.0f}-{hi:.0f}",
                     f"{d:.1f}" if d is not None else "not executed",
                     "ok" if d is not None and lo <= d <= hi else "out of window"])
    parts.append(_table(rows, ["Phase", "Class", "Unit", "Window (min)", "Actual (min)", "Status"], {3, 4}))

    trend = _trend_png(b, r.golden, b.tags)
    if trend:
        parts += ["<h2>Trends</h2>", "<div class='sub'>Dotted lines mark phase transitions.</div>", trend]

    if r.alarm_summary:
        s = r.alarm_summary
        parts += ["<h2>Alarm performance (ISA-18.2)</h2>",
                  "<div class='kpi'>"
                  f"<div><b>{s['activations']}</b><span>activations</span></div>"
                  f"<div><b>{s['rate_per_10min']}</b><span>per 10 min</span></div>"
                  f"<div><b>{len(s['floods'])}</b><span>flood periods</span></div>"
                  f"<div><b>{len(s['chattering'])}</b><span>chattering tags</span></div>"
                  f"<div><b>{s['top10_share_%']}%</b><span>from top 10 tags</span></div></div>",
                  f"<p>Console load is <b>{_h(s['band'])}</b> against the ISA-18.2 target of "
                  f"{alarm_mod.ACCEPTABLE_PER_10MIN} alarm per 10 minutes.</p>"]
        if len(s["bad_actors"]):
            parts += ["<h3>Bad actors</h3>",
                      _table([[t, describe(t), row.activations, row.priority, row["share_%"]]
                              for t, row in s["bad_actors"].iterrows()],
                             ["Tag", "Meaning", "Activations", "Priority", "Share %"], {2, 4})]
        if len(s["chattering"]):
            parts += ["<h3>Chattering</h3>",
                      _table([[t, n, "deadband / on-delay review"] for t, n in s["chattering"].items()],
                             ["Tag", "Transitions in worst minute", "Recommended action"], {1})]
        if s["floods"]:
            parts += ["<h3>Flood periods</h3>",
                      _table([[str(f), f.count] for f in s["floods"]], ["Window", "Alarms"], {1})]

    if r.tag_register is not None:
        bad = {f.tag for f in (r.tag_findings or [])}
        parts += ["<h2>Tag register</h2>",
                  f"<div class='sub'>{len(r.tag_register)} tags, "
                  f"{len(r.tag_register) - len(bad)} conforming to the naming standard.</div>",
                  _table([[t["tag"], describe(t["tag"]), t.get("description", ""),
                           t.get("eu", ""), "ok" if t["tag"] not in bad else "non-conforming"]
                          for t in r.tag_register],
                         ["Tag", "Expansion", "Description", "EU", "Standard"])]
        if r.tag_findings:
            parts += ["<h3>Naming findings</h3>",
                      _table([[f.tag, f.rule, f.message, f.suggestion] for f in r.tag_findings],
                             ["Tag", "Rule", "Finding", "Suggested name"])]

    parts.append(f"<div class='foot'>Generated by batchlab {_h(__import__('batchlab').__version__)} on "
                 f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC. "
                 f"Demonstration data: not a GMP record.</div></div></body></html>")
    return "".join(parts)


def batch_report_markdown(r: ReportInput) -> str:
    b, rec = r.batch, r.recipe
    lines = [f"# Batch report {b.batch_id}", "",
             f"{rec.product} | recipe {rec.id} v{rec.version} | unit {b.unit or '-'}", "",
             f"**{disposition(r.deviations)}**", "",
             f"Duration {b.duration_min:.0f} min over {len(b.phases)} phases, {len(b.tags)} tags.", "",
             "## Exceptions", ""]
    lines += [f"- {d}" for d in r.deviations] or ["- none"]
    lines += ["", "## Phase execution", "", "| Phase | Window (min) | Actual (min) | Status |",
              "|---|---|---|---|"]
    actual = b.phase_durations()
    for ph in rec.phases:
        lo, hi = ph.duration_min
        d = actual.get(ph.id)
        status = "ok" if d is not None and lo <= d <= hi else "out of window"
        lines.append(f"| {ph.id} | {lo:.0f}-{hi:.0f} | "
                     f"{f'{d:.1f}' if d is not None else 'not executed'} | {status} |")
    if r.alarm_summary:
        s = r.alarm_summary
        lines += ["", "## Alarm performance (ISA-18.2)", "",
                  f"- {s['activations']} activations, {s['rate_per_10min']} per 10 min ({s['band']})",
                  f"- {len(s['floods'])} flood periods, {len(s['chattering'])} chattering tags",
                  f"- top 10 tags account for {s['top10_share_%']}% of the load"]
    return "\n".join(lines) + "\n"
