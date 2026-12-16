import numpy as np
import pytest

from batchlab.golden import POINTS, build
from tests.conftest import DATA, REFERENCE


def test_profile_covers_every_phase_and_tag(golden, batch):
    b = batch("B2026-101")
    assert len(golden.profiles) == len(b.phases) * len(b.tags)
    prof = golden.profiles[("PH-122", "BR2001_TIC101_PV")]
    assert prof.n_batches == len(REFERENCE)
    assert prof.mean.shape == (POINTS,) and np.all(prof.sd >= 0)
    assert 36 < prof.mean.mean() < 38


def test_needs_at_least_two_reference_batches(batch):
    with pytest.raises(ValueError, match="at least two"):
        build([batch("B2026-101")])


def test_sd_floor_keeps_a_quiet_tag_from_a_hairline_band(golden):
    prof = golden.profiles[("PH-122", "BR2001_PT106_PV")]
    lo, hi = prof.band()
    assert np.all(hi - lo > 0)
    assert prof.sd_floor >= float(np.median(prof.sd))


def test_a_reference_batch_raises_no_excursion(golden, batch):
    for bid in REFERENCE[:3]:
        assert golden.compare(batch(bid)) == []


def test_the_seeded_excursion_is_found(golden, batch):
    ex = golden.compare(batch("B2026-201"))
    assert ex, "the GROWTH temperature upset must be detected"
    worst = ex[0]
    assert worst.phase == "PH-122" and worst.tag == "BR2001_TIC101_PV"
    assert worst.max_sigma > 10 and worst.peak_value > 37.5
    assert "golden band" in str(worst)
