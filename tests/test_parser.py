import pytest

from app.services import prescription_parser as pp


def parse(db, text):
    return pp.parse_lines(db, [{"id": 1, "text": text, "confidence": 90}])


@pytest.mark.parametrize(
    "text, name, dose, freq, duration",
    [
        ("1. Tab Glycomet 500 mg 1-0-1 x 30 days", "Glycomet", "500 mg", "1-0-1", "30 days"),
        ("Tab. Amaryl M 1mg OD after breakfast", "Amaryl M", "1 mg", "OD", None),
        ("Inj Lantus 20 units HS", "Lantus", "20 units", "HS", None),
        ("T. Telma 40 once daily for 3 months", "Telma", "40", "OD", "3 months"),
        ("Cap Omez 20mg BD x 14d", "Omez", "20 mg", "BD", "14 days"),
        ("Tab Glycomt 500mg BD", "Glycomet", "500 mg", "BD", None),
    ],
)
def test_medicine_lines(db, text, name, dose, freq, duration):
    result = parse(db, text)
    assert len(result.items) == 1
    item = result.items[0]
    assert item["matched_name"] == name
    assert (item["dose"], item["frequency"], item["duration"]) == (dose, freq, duration)


def test_typo_is_not_exact(db):
    item = parse(db, "Tab Glycomt 500mg BD").items[0]
    assert item["match_exact"] == 0
    assert item["match_score"] < 100


def test_exact_name_is_exact(db):
    assert parse(db, "Tab Glycomet 500 mg BD").items[0]["match_exact"] == 1


def test_unknown_brand_is_kept_but_unmatched(db):
    item = parse(db, "Syp Cheston 5 ml TDS").items[0]
    assert item["matched_name"] is None
    assert item["dose"] == "5 ml"
    assert item["frequency"] == "TDS"


@pytest.mark.parametrize(
    "text",
    ["Patient: Ravi Kumar (demo) Age 58/M", "Date: 15/12/2026", "Dr. Anita Rao, MD", "Rx", "City Diabetes Clinic (demo)"],
)
def test_non_medicine_lines_are_skipped(db, text):
    result = parse(db, text)
    assert result.items == []
    assert len(result.skipped) == 1


def test_continuation_line_merges_into_previous_item(db):
    lines = [
        {"id": 1, "text": "Tab Glycomet 500 mg"},
        {"id": 2, "text": "1-0-1 x 30 days"},
    ]
    result = pp.parse_lines(db, lines)
    assert len(result.items) == 1
    item = result.items[0]
    assert (item["frequency"], item["duration"]) == ("1-0-1", "30 days")


def test_combination_brand_has_two_ingredients(db):
    item = parse(db, "Tab Amaryl M 1 mg 1-0-0").items[0]
    assert len(item["drug_ids"]) == 2


def test_weekly_beats_daily():
    assert pp._extract("Inj Ozempic 0.25 mg once weekly")[2] == "Weekly"


def test_describe_frequency():
    assert pp.describe_frequency("1-0-1") == "1 morning, 1 night"
    assert pp.describe_frequency("BD") == "Twice daily"
    assert pp.describe_frequency(None) == ""
