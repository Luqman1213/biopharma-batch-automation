import pytest

from batchlab.historian import HistorianError, load_batch, load_batches, resample
from tests.conftest import DATA, REFERENCE


def test_batch_loads_with_phases_and_tags(batch):
    b = batch("B2026-101")
    assert b.batch_id == "B2026-101" and b.unit == "BR2001"
    assert b.phases == ["PH-111", "PH-112", "PH-121", "PH-122", "PH-123", "PH-131"]
    assert "BR2001_TIC101_PV" in b.tags and "batch_id" not in b.tags
    assert b.sample_interval_s == 60.0


def test_phase_durations_sum_to_the_batch(batch):
    b = batch("B2026-101")
    assert abs(sum(b.phase_durations().values()) - (b.duration_min + 1)) < 1e-6


def test_long_feed_batch_really_is_long(batch):
    assert batch("B2026-202").phase_durations()["PH-123"] == 265.0


def test_missing_column_is_reported(tmp_path):
    p = tmp_path / "bad.csv"
    p.write_text("timestamp,value\n2026-01-01 00:00:00,1\n")
    with pytest.raises(HistorianError, match="missing column"):
        load_batch(p)


def test_out_of_order_timestamps_are_rejected(tmp_path):
    p = tmp_path / "bad.csv"
    p.write_text("timestamp,phase,X\n2026-01-01 00:01:00,A,1\n2026-01-01 00:00:00,A,2\n")
    with pytest.raises(HistorianError, match="not in order"):
        load_batch(p)


def test_resample_keeps_the_phase_column(batch):
    df = resample(batch("B2026-101"), "5min")
    assert "phase" in df.columns and len(df) < len(batch("B2026-101").data)


def test_load_batches_reads_them_all():
    assert len(load_batches(DATA / "batches")) == len(REFERENCE) + 2
