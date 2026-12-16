import pandas as pd
import pytest

from batchlab import alarms
from tests.conftest import DATA


@pytest.fixture(scope="module")
def log():
    return alarms.load_alarms(DATA / "alarms.csv")


def test_load_normalises_columns(log):
    assert set(alarms.REQUIRED) <= set(log.columns)
    assert log["timestamp"].is_monotonic_increasing
    assert set(log["state"]) <= {"ACT", "RTN"}


def test_missing_column_is_reported(tmp_path):
    p = tmp_path / "bad.csv"
    p.write_text("timestamp,tag\n2026-01-01 00:00:00,X\n")
    with pytest.raises(alarms.AlarmError, match="missing column"):
        alarms.load_alarms(p)


def test_rate_and_band(log):
    rate = alarms.rate_per_10min(log)
    assert rate > 0
    assert alarms.performance_band(0.5) == "acceptable"
    assert alarms.performance_band(1.8) == "maximum manageable"
    assert alarms.performance_band(7.0) == "overloaded"


def test_flood_detection_finds_the_transfer(log):
    f = alarms.floods(log)
    assert f, "the seeded transfer flood must be detected"
    assert max(x.count for x in f) > alarms.FLOOD_PER_10MIN


def test_flood_threshold_is_respected(log):
    assert len(alarms.floods(log, threshold=1000)) == 0


def test_chattering_tag_is_found(log):
    chat = alarms.chattering(log)
    assert "BR2001_AIC102_PV" in chat.index
    assert chat["BR2001_AIC102_PV"] >= alarms.CHATTER_TRANSITIONS_PER_MIN


def test_bad_actors_are_ranked(log):
    actors = alarms.bad_actors(log, top=5)
    assert len(actors) == 5
    assert actors["activations"].is_monotonic_decreasing
    assert 0 < actors["share_%"].sum() <= 100


def test_standing_alarm_is_reported(log):
    assert "CF3010_SIC202_PV" in alarms.stale(log, hours=4).index


def test_summary_shape(log):
    s = alarms.summary(log)
    assert s["activations"] == len(alarms.activations(log))
    assert s["band"] in {"acceptable", "maximum manageable", "overloaded"}
    assert s["unique_tags"] >= 5


def test_empty_log_does_not_crash():
    empty = pd.DataFrame({"timestamp": pd.to_datetime([]), "tag": [], "priority": [], "state": []})
    assert alarms.rate_per_10min(empty) == 0.0
    assert alarms.floods(empty) == []
