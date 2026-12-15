"""Synthetic demo patients. These people do not exist."""
from .patient_store import insert_patient

_NOTE = "Synthetic demo record."

DEMO_PATIENTS = (
    {
        "name": "Ravi Kumar (demo)", "age": 58, "sex": "M", "weight_kg": 82, "height_cm": 170,
        "diabetes_duration_years": 9, "hba1c": 8.4, "egfr": 74, "bp_systolic": 138, "bp_diastolic": 86,
        "hypertension": 1, "dyslipidemia": 1, "notes": _NOTE, "allergies": [("penicillin", "Rash")],
    },
    {
        "name": "Meena Iyer (demo)", "age": 64, "sex": "F", "weight_kg": 71, "height_cm": 156,
        "diabetes_duration_years": 14, "hba1c": 9.1, "egfr": 48, "bp_systolic": 146, "bp_diastolic": 88,
        "ckd": 1, "hypertension": 1, "notes": _NOTE, "allergies": [("sulfa", "Hives")],
    },
    {
        "name": "Arjun Das (demo)", "age": 47, "sex": "M", "weight_kg": 96, "height_cm": 172,
        "diabetes_duration_years": 3, "hba1c": 7.2, "egfr": 95, "bp_systolic": 126, "bp_diastolic": 80,
        "notes": _NOTE, "allergies": [],
    },
    {
        "name": "Lakshmi Narayanan (demo)", "age": 71, "sex": "F", "weight_kg": 60, "height_cm": 150,
        "diabetes_duration_years": 20, "hba1c": 8.8, "egfr": 36, "bp_systolic": 132, "bp_diastolic": 74,
        "heart_failure": 1, "ckd": 1, "hypertension": 1, "notes": _NOTE, "allergies": [("aspirin", "Wheeze")],
    },
    {
        "name": "Farah Khan (demo)", "age": 52, "sex": "F", "weight_kg": 78, "height_cm": 160,
        "diabetes_duration_years": 6, "hba1c": 7.8, "egfr": 88, "bp_systolic": 130, "bp_diastolic": 82,
        "dyslipidemia": 1, "notes": _NOTE, "allergies": [],
    },
)


def ensure_demo_patients(db, doctor_id):
    """Add the demo patients when the patient table is empty. Returns how many were added."""
    if db.execute("SELECT COUNT(*) FROM patients").fetchone()[0]:
        return 0
    for record in DEMO_PATIENTS:
        patient_id = insert_patient(db, record, doctor_id)
        for allergen, reaction in record["allergies"]:
            db.execute(
                "INSERT INTO patient_allergies (patient_id, allergen, reaction) VALUES (?, ?, ?)",
                (patient_id, allergen, reaction),
            )
    db.commit()
    return len(DEMO_PATIENTS)
