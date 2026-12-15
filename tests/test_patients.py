from app.services import patient_form
from app.services.allergies import resolve
from tests.conftest import VALID_PATIENT


def make_patient(doctor, **overrides):
    data = {**VALID_PATIENT, **overrides}
    response = doctor.post("/patients/new", data)
    assert response.status_code == 302, response.get_data(as_text=True)
    return response.headers["Location"]


def test_doctor_can_add_a_patient(doctor):
    location = make_patient(doctor)
    assert location.endswith("/patients/1")
    html = doctor.get(location).get_data(as_text=True)
    assert "Test Patient" in html and "P-0001" in html
    assert "27.7" in html  # BMI is calculated from 80 kg and 170 cm: 80 / 1.7**2
    assert "Hypertension" in html


def test_codes_count_up(doctor):
    make_patient(doctor, name="First")
    make_patient(doctor, name="Second")
    html = doctor.get("/patients/").get_data(as_text=True)
    assert "P-0001" in html and "P-0002" in html


def test_validation_messages(doctor):
    response = doctor.post(
        "/patients/new",
        {"name": "", "age": "12", "sex": "", "hba1c": "abc", "bp_systolic": "130", "egfr": "250"},
    )
    assert response.status_code == 422
    html = response.get_data(as_text=True)
    assert "Enter the patient&#39;s name or an alias." in html
    assert "Age must be between 18 and 120." in html
    assert "Choose a sex." in html
    assert "HbA1c must be a number." in html
    assert "eGFR must be between 1 and 200." in html
    assert "Enter both blood pressure values" in html


def test_form_keeps_what_was_typed(doctor):
    response = doctor.post("/patients/new", {**VALID_PATIENT, "age": "12"})
    assert response.status_code == 422
    html = response.get_data(as_text=True)
    assert 'value="Test Patient"' in html
    assert 'value="8.1"' in html


def test_nothing_is_saved_when_validation_fails(doctor, db):
    doctor.post("/patients/new", {**VALID_PATIENT, "age": "12"})
    assert db.execute("SELECT COUNT(*) FROM patients").fetchone()[0] == 0


def test_blood_pressure_order_is_checked(doctor):
    response = doctor.post("/patients/new", {**VALID_PATIENT, "bp_systolic": "70", "bp_diastolic": "90"})
    assert response.status_code == 422
    assert "Systolic pressure must be higher than diastolic." in response.get_data(as_text=True)


def test_optional_values_may_be_empty(doctor):
    location = make_patient(
        doctor,
        weight_kg="", height_cm="", hba1c="", egfr="", bp_systolic="", bp_diastolic="", hypertension="",
    )
    html = doctor.get(location).get_data(as_text=True)
    assert html.count("Not recorded") >= 6


def test_edit_changes_values_and_conditions(doctor):
    location = make_patient(doctor)
    page = doctor.get(location + "/edit").get_data(as_text=True)
    assert 'value="8.1"' in page and "checked" in page
    response = doctor.post(location + "/edit", {**VALID_PATIENT, "hba1c": "7.4", "hypertension": "", "ckd": "on"})
    assert response.status_code == 302
    html = doctor.get(location).get_data(as_text=True)
    assert "7.4" in html and "Chronic kidney disease" in html and "Hypertension" not in html


def test_pharmacist_can_view_but_not_change(doctor, pharmacist):
    location = make_patient(doctor)
    assert pharmacist.get("/patients/").status_code == 200
    html = pharmacist.get(location).get_data(as_text=True)
    assert "Test Patient" in html
    assert "/edit" not in html and "Add allergy" not in html
    assert pharmacist.get(location + "/edit").status_code == 403
    assert pharmacist.post(location + "/allergies", {"allergen": "penicillin"}).status_code == 403


def test_search_by_name_code_and_literal_wildcards(doctor):
    make_patient(doctor, name="Alpha Person")
    make_patient(doctor, name="Beta Person")
    assert "Alpha Person" in doctor.get("/patients/?q=alpha").get_data(as_text=True)
    assert "Beta Person" not in doctor.get("/patients/?q=alpha").get_data(as_text=True)
    assert "Beta Person" in doctor.get("/patients/?q=P-0002").get_data(as_text=True)
    assert "No patients match that search" in doctor.get("/patients/?q=%25").get_data(as_text=True)


def test_unknown_patient_is_404(doctor):
    assert doctor.get("/patients/999").status_code == 404


# ---------------------------------------------------------------- allergies

def test_allergy_add_resolve_and_remove(doctor, db):
    location = make_patient(doctor)
    response = doctor.post(location + "/allergies", {"allergen": "Penicillin", "reaction": "Rash"})
    assert response.status_code == 302
    html = doctor.get(location).get_data(as_text=True)
    assert "Penicillin class" in html
    assert "Cephalosporin class, advisory" in html

    allergy_id = db.execute("SELECT id FROM patient_allergies").fetchone()[0]
    doctor.post(f"{location}/allergies/{allergy_id}/delete")
    assert db.execute("SELECT COUNT(*) FROM patient_allergies").fetchone()[0] == 0


def test_duplicate_allergy_is_not_added_twice(doctor, db):
    location = make_patient(doctor)
    doctor.post(location + "/allergies", {"allergen": "penicillin"})
    doctor.post(location + "/allergies", {"allergen": "PENICILLIN"})
    assert db.execute("SELECT COUNT(*) FROM patient_allergies").fetchone()[0] == 1


def test_unrecognised_allergy_says_so(doctor):
    location = make_patient(doctor)
    doctor.post(location + "/allergies", {"allergen": "pencilin"})
    assert "Not recognised" in doctor.get(location).get_data(as_text=True)


def test_resolve_handles_brands_generics_and_synonyms(db):
    assert {(r["match_type"], r["match_value"]) for r in resolve(db, "sulfa")} >= {
        ("class", "Sulfonamide antibiotic"),
        ("class", "Sulfonylurea"),
    }
    # A brand name resolves to its ingredients.
    assert {r["match_value"] for r in resolve(db, "Augmentin")} == {"amoxicillin", "clavulanic acid"}
    # A generic name resolves to itself.
    assert {r["match_value"] for r in resolve(db, "metformin")} == {"metformin"}
    assert resolve(db, "unknown thing") == []
    # High-priority flags come before advisory ones.
    levels = [r["level"] for r in resolve(db, "sulfa")]
    assert levels == sorted(levels, key=lambda level: 0 if level == "high" else 1)
    assert levels[0] == "high"


def test_allergy_input_limits(doctor, db):
    location = make_patient(doctor)
    doctor.post(location + "/allergies", {"allergen": "x" * 61})
    doctor.post(location + "/allergies", {"allergen": "   "})
    assert db.execute("SELECT COUNT(*) FROM patient_allergies").fetchone()[0] == 0


def test_pages_escape_user_text(doctor):
    make_patient(doctor, name="<script>alert(1)</script>")
    html = doctor.get("/patients/").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


def test_parse_accepts_a_complete_form():
    data, errors = patient_form.parse({**VALID_PATIENT})
    assert errors == {}
    assert data["age"] == 55 and data["hba1c"] == 8.1 and data["hypertension"] == 1 and data["ckd"] == 0
