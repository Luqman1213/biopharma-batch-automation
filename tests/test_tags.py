import pytest

from batchlab.tags import audit, check_tag, conformance, describe, load_register
from tests.conftest import DATA, EQUIPMENT

UNITS = set(EQUIPMENT)


def test_conforming_tag_has_no_findings():
    assert check_tag("BR2001_TIC101_PV", UNITS) == []


def test_expansion_is_human_readable():
    assert describe("BR2001_TIC101_PV") == \
        "temperature indicator controller 101 on BR2001 - process value"
    assert describe("CF3010_FIC201_SP").endswith("setpoint")
    assert describe("nonsense") == "non-conforming tag"


@pytest.mark.parametrize("tag,rule,fix", [
    ("br2001_tic101_op", "case", "BR2001_TIC101_OP"),
    ("BR2001-AIC102-SP", "format", "BR2001_AIC102_SP"),
    ("BR2001_TIC101_VALUE", "attribute", "BR2001_TIC101_PV"),
])
def test_violations_are_detected_and_repaired(tag, rule, fix):
    findings = check_tag(tag, UNITS)
    assert any(f.rule == rule for f in findings)
    assert any(f.suggestion == fix for f in findings)


def test_unknown_isa_letter_and_unregistered_unit():
    assert any(f.rule == "isa-5.1" for f in check_tag("BR2001_XIC108_PV", UNITS))
    assert any(f.rule == "register" for f in check_tag("BR9999_TIC101_PV", UNITS))
    assert not any(f.rule == "register" for f in check_tag("BR9999_TIC101_PV", None))


def test_register_audit_finds_the_duplicate():
    reg = load_register(DATA / "tag_register.csv")
    findings, dupes = audit(reg, UNITS)
    assert len(dupes) == 1 and dupes[0].tag == "BR2001_AIC102_PV"
    assert {f.tag for f in findings} == {
        "br2001_tic101_op", "BR2001-AIC102-SP", "BR2001_XIC108_PV",
        "BR2001_TIC101_VALUE", "BR9999_TIC101_PV"}


def test_conformance_score():
    reg = load_register(DATA / "tag_register.csv")
    assert 60 < conformance(reg, UNITS) < 80
    assert conformance([{"tag": "BR2001_TIC101_PV"}], UNITS) == 100.0
