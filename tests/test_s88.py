import pytest
import yaml

from batchlab.s88 import RecipeError, load_recipe, validate
from tests.conftest import DATA, EQUIPMENT


def test_recipe_parses_into_the_s88_hierarchy(recipe):
    assert recipe.id == "RCP-MAB-2000L" and recipe.product == "mAb-X1"
    assert [p.id for p in recipe.phases] == ["PH-111", "PH-112", "PH-121", "PH-122",
                                             "PH-123", "PH-131"]
    growth = recipe.phase("PH-122")
    assert growth.unit == "BR2001" and growth.duration_min == (220, 320)
    assert {p.name for p in growth.parameters} == {"temperature", "ph", "dissolved_oxygen",
                                                   "agitation"}


def test_every_parameter_is_linked_to_a_tag_and_a_unit(recipe):
    for ph in recipe.phases:
        for p in ph.parameters:
            assert p.tag and p.unit
            assert p.contains(p.setpoint)


def test_total_duration(recipe):
    lo, hi = recipe.total_duration_min
    assert lo == 495 and hi == 800


def test_shipped_recipe_validates_clean(recipe):
    assert validate(recipe, EQUIPMENT) == []


def _mutate(tmp_path, fn):
    raw = yaml.safe_load((DATA / "recipe_mab_2000L.yaml").read_text())
    fn(raw)
    p = tmp_path / "r.yaml"
    p.write_text(yaml.safe_dump(raw))
    return load_recipe(p)


def test_setpoint_outside_limits_is_a_finding(tmp_path):
    def break_it(raw):
        raw["unit_procedures"][0]["operations"][1]["phases"][1]["parameters"]["temperature"]["setpoint"] = 45
    findings = validate(_mutate(tmp_path, break_it), EQUIPMENT)
    assert any("setpoint 45" in f and "outside limits" in f for f in findings)


def test_phase_on_a_unit_that_cannot_run_it(tmp_path):
    def break_it(raw):
        raw["unit_procedures"][0]["operations"][0]["phases"][0]["unit"] = "CF3010"
    findings = validate(_mutate(tmp_path, break_it), EQUIPMENT)
    assert any("cannot execute phase class 'CHARGE'" in f for f in findings)


def test_unknown_unit_and_bad_duration(tmp_path):
    def break_it(raw):
        raw["unit_procedures"][0]["operations"][0]["phases"][0]["unit"] = "ZZ0000"
        raw["unit_procedures"][0]["operations"][0]["phases"][0]["duration_min"] = [60, 30]
    findings = validate(_mutate(tmp_path, break_it), EQUIPMENT)
    assert any("not in the equipment register" in f for f in findings)
    assert any("not a valid range" in f for f in findings)


def test_missing_key_is_reported_with_the_file_name(tmp_path):
    p = tmp_path / "bad.yaml"
    p.write_text(yaml.safe_dump({"id": "X", "name": "x", "version": 1}))
    with pytest.raises(RecipeError, match="bad.yaml: missing key"):
        load_recipe(p)
