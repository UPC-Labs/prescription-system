import shutil

import pytest

from app.db import DATA_DIR
from app.services.drug_lookup import lookup, normalize
from app.services.seed import seed_knowledge_base


def names(results):
    return [r["name"] for r in results]


def ingredient_names(result):
    return {i["generic_name"] for i in result["ingredients"]}


# ---------------------------------------------------------------- seeding

def test_seed_loads_everything(db):
    counts = {
        table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in ("drugs", "brands", "brand_ingredients", "allergy_map", "interactions")
    }
    assert counts["drugs"] >= 60
    assert counts["brands"] >= 100
    assert counts["brand_ingredients"] > counts["brands"]  # some brands are combinations
    assert counts["allergy_map"] > 20
    assert counts["interactions"] > 50


def test_seed_twice_changes_nothing(db):
    before = [db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("drugs", "brands", "interactions", "allergy_map")]
    ids_before = [r[0] for r in db.execute("SELECT id FROM drugs ORDER BY id")]
    seed_knowledge_base(db, DATA_DIR)
    db.commit()
    after = [db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("drugs", "brands", "interactions", "allergy_map")]
    assert before == after
    assert ids_before == [r[0] for r in db.execute("SELECT id FROM drugs ORDER BY id")]


def test_every_brand_has_an_ingredient(db):
    orphans = db.execute(
        "SELECT brand_name FROM brands WHERE id NOT IN (SELECT brand_id FROM brand_ingredients)"
    ).fetchall()
    assert orphans == []


def test_unknown_ingredient_stops_the_load_with_a_line_number(db, tmp_path):
    bad = tmp_path / "data"
    shutil.copytree(DATA_DIR, bad)
    with open(bad / "brands.csv", "a", encoding="utf-8") as handle:
        handle.write("Fakebrand,notadrug\n")
    with pytest.raises(ValueError, match=r"brands\.csv line \d+: unknown ingredient 'notadrug'"):
        seed_knowledge_base(db, bad)


def test_unknown_interaction_drug_stops_the_load(db, tmp_path):
    bad = tmp_path / "data"
    shutil.copytree(DATA_DIR, bad)
    with open(bad / "interactions.csv", "a", encoding="utf-8") as handle:
        handle.write("metformin,notadrug,major,Example.,\n")
    with pytest.raises(ValueError, match=r"interactions\.csv line \d+: unknown drug 'notadrug'"):
        seed_knowledge_base(db, bad)


def _pair(db, a, b):
    ids = {r["generic_name"]: r["id"] for r in db.execute("SELECT id, generic_name FROM drugs")}
    low, high = sorted((ids[a], ids[b]))
    return db.execute(
        "SELECT severity FROM interactions WHERE drug_a_id = ? AND drug_b_id = ?", (low, high)
    ).fetchone()


def test_interaction_pairs_are_stored_once_in_order(db):
    assert db.execute("SELECT COUNT(*) FROM interactions WHERE drug_a_id >= drug_b_id").fetchone()[0] == 0
    assert _pair(db, "warfarin", "aspirin")["severity"] == "major"
    assert _pair(db, "aspirin", "warfarin")["severity"] == "major"


def test_class_rules_expand_to_every_member(db):
    # Sulfonylurea + insulin (wildcard class) reaches all three insulin classes.
    for sulfonylurea in ("glimepiride", "gliclazide", "glipizide", "glibenclamide"):
        for insulin in ("insulin glargine", "insulin aspart", "insulin isophane (NPH)"):
            assert _pair(db, sulfonylurea, insulin)["severity"] == "moderate"


def test_ingredient_level_interactions_catch_combination_products(db):
    # Septran contains trimethoprim; the potassium interaction is defined on the ingredient.
    assert _pair(db, "losartan", "trimethoprim") is not None


# ---------------------------------------------------------------- normalize

def test_normalize_drops_strength_form_and_numbers():
    assert normalize("Tab. Glycomet-GP 1 mg") == "glycomet gp"
    assert normalize("Amaryl M 1mg tablet") == "amaryl m"
    assert normalize("DOLO 650") == "dolo"
    assert normalize("   ") == ""


# ---------------------------------------------------------------- lookup

def test_exact_brand_lists_every_ingredient(db):
    result = lookup(db, "Glycomet-GP")[0]
    assert result["name"] == "Glycomet-GP"
    assert result["exact"] and result["confidence"] == "exact"
    assert ingredient_names(result) == {"metformin", "glimepiride"}


def test_prescription_style_text_matches_exactly(db):
    result = lookup(db, "Tab Amaryl M 1mg")[0]
    assert result["name"] == "Amaryl M"
    assert result["exact"]
    assert ingredient_names(result) == {"glimepiride", "metformin"}


def test_insulin_premix_has_two_ingredients(db):
    result = lookup(db, "Mixtard")[0]
    assert ingredient_names(result) == {"insulin human (regular)", "insulin isophane (NPH)"}


def test_typos_are_suggestions_never_exact(db):
    result = lookup(db, "Glycomt")[0]
    assert result["name"] == "Glycomet"
    assert not result["exact"]
    assert result["confidence"] in ("close", "check")


def test_misspelled_generic_is_suggested(db):
    assert lookup(db, "glimepride")[0]["name"] == "glimepiride"


def test_look_alike_names_stay_separate(db):
    for name in ("glipizide", "glimepiride", "gliclazide", "glibenclamide"):
        results = lookup(db, name)
        assert names(results) == [name], f"{name} should match only itself"
        assert results[0]["exact"]


def test_nonsense_returns_nothing(db):
    assert lookup(db, "zzzzzz qqqq") == []
    assert lookup(db, "") == []


def test_match_endpoint_requires_login_and_returns_json(anon, doctor):
    assert anon.get("/drugs/api/match?q=glycomet").status_code == 302
    response = doctor.get("/drugs/api/match?q=Glycomet-GP")
    assert response.status_code == 200
    assert response.get_json()[0]["name"] == "Glycomet-GP"


# ---------------------------------------------------------------- pages

def test_drug_library_search_by_brand_and_category(doctor):
    html = doctor.get("/drugs/?q=amaryl").get_data(as_text=True)
    assert "glimepiride" in html and "gliclazide" not in html
    html = doctor.get("/drugs/?category=antibiotic").get_data(as_text=True)
    assert "amoxicillin" in html and "metformin" not in html


def test_library_search_treats_percent_literally(doctor):
    html = doctor.get("/drugs/?q=%25").get_data(as_text=True)
    assert "No drugs match" in html


def test_drug_detail_shows_brands_and_interactions(db, doctor):
    drug_id = db.execute("SELECT id FROM drugs WHERE generic_name = 'warfarin'").fetchone()[0]
    html = doctor.get(f"/drugs/{drug_id}").get_data(as_text=True)
    assert "Coumadin" in html
    assert "aspirin" in html and "Major" in html
    assert doctor.get("/drugs/999999").status_code == 404
