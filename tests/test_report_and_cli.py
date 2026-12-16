from pathlib import Path

from batchlab import alarms as alarm_mod
from batchlab import tags as tag_mod
from batchlab.__main__ import main
from batchlab.report import ReportInput, batch_report_html, batch_report_markdown
from batchlab.review import review
from tests.conftest import DATA, EQUIPMENT


def _input(batch, recipe, golden, bid):
    b = batch(bid)
    reg = tag_mod.load_register(DATA / "tag_register.csv")
    findings, dupes = tag_mod.audit(reg, set(EQUIPMENT))
    return ReportInput(b, recipe, review(b, recipe, golden),
                       alarm_mod.summary(alarm_mod.load_alarms(DATA / "alarms.csv")),
                       findings + dupes, reg, golden)


def test_html_report_is_self_contained_and_states_the_verdict(batch, recipe, golden):
    html = batch_report_html(_input(batch, recipe, golden, "B2026-201"))
    assert html.startswith("<!DOCTYPE html>") and html.rstrip().endswith("</html>")
    assert "REJECT" in html and "B2026-201" in html
    assert "data:image/png;base64," in html            # trend chart embedded, no external files
    assert "http://" not in html and "https://" not in html
    assert "ISA-18.2" in html and "Tag register" in html
    assert "temperature indicator controller 101" in html


def test_release_report_says_no_exceptions(batch, recipe, golden):
    html = batch_report_html(_input(batch, recipe, golden, "B2026-101"))
    assert "RELEASE" in html and "No exceptions" in html


def test_markdown_report(batch, recipe, golden):
    md = batch_report_markdown(_input(batch, recipe, golden, "B2026-202"))
    assert md.startswith("# Batch report B2026-202")
    assert "HOLD" in md and "| PH-123 | 150-240 | 265.0 | out of window |" in md


def test_cli_commands(capsys, tmp_path, monkeypatch):
    assert main(["recipe"]) == 0
    assert "0 finding(s)" in capsys.readouterr().out
    assert main(["tags"]) == 1                      # the register deliberately contains violations
    out = capsys.readouterr().out
    assert "duplicate" in out and "conforming" in out
    assert main(["alarms"]) == 0
    assert "bad actors" in capsys.readouterr().out
    assert main(["review", "B2026-101"]) == 0
    assert main(["review", "B2026-201"]) == 1       # critical deviation -> non-zero exit
    assert main(["report", "B2026-201"]) == 0
    assert Path("build/batch_report_B2026-201.html").exists()
