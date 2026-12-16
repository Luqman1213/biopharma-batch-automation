from batchlab.review import check_durations, check_parameters, disposition, review


def test_a_reference_batch_releases_clean(batch, recipe, golden):
    devs = review(batch("B2026-101"), recipe, golden)
    assert devs == []
    assert disposition(devs) == "RELEASE - no exceptions"


def test_temperature_excursion_is_critical(batch, recipe, golden):
    devs = review(batch("B2026-201"), recipe, golden)
    cpp = [d for d in devs if d.kind == "cpp-excursion"]
    assert len(cpp) == 1
    assert cpp[0].severity == "critical" and cpp[0].phase == "PH-122"
    assert "BR2001_TIC101_PV" in cpp[0].detail
    assert disposition(devs).startswith("REJECT")


def test_long_phase_is_a_major_deviation_not_a_rejection(batch, recipe, golden):
    devs = review(batch("B2026-202"), recipe, golden)
    assert [d.kind for d in devs] == ["phase-duration"]
    assert devs[0].phase == "PH-123" and "265.0 min" in devs[0].detail
    assert disposition(devs).startswith("HOLD")


def test_hold_window_excludes_the_ramp(batch, recipe):
    """Sterilisation temperature is only in limits during the hold, not during heat-up."""
    b = batch("B2026-101")
    assert check_parameters(b, recipe) == []
    phase = b.phase_slice("PH-112")["BR2001_TIC101_PV"]
    assert phase.min() < 119          # the ramp really does start well below the limit
    assert phase.max() > 119


def test_durations_pass_for_a_reference_batch(batch, recipe):
    assert check_durations(batch("B2026-101"), recipe) == []


def test_disposition_ladder():
    from batchlab.review import Deviation
    assert disposition([]).startswith("RELEASE - no")
    assert disposition([Deviation("minor", "golden-band", "P", "x")]).startswith("RELEASE with")
    assert disposition([Deviation("major", "phase-duration", "P", "x")]).startswith("HOLD")
    assert disposition([Deviation("critical", "cpp-excursion", "P", "x")]).startswith("REJECT")
