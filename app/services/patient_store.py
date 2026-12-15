"""Reading and writing patient rows. Column names come from this constant, never from user input."""
from uuid import uuid4

COLUMNS = (
    "name", "age", "sex", "weight_kg", "height_cm", "diabetes_duration_years",
    "hba1c", "egfr", "bp_systolic", "bp_diastolic",
    "heart_failure", "ascvd", "ckd", "hypertension", "dyslipidemia", "notes",
)


FLAG_COLUMNS = ("heart_failure", "ascvd", "ckd", "hypertension", "dyslipidemia")


def _params(data):
    """Every column, with condition flags defaulting to 0 (the table does not allow NULL there)."""
    return {
        column: (data.get(column) or 0) if column in FLAG_COLUMNS else data.get(column)
        for column in COLUMNS
    }


def insert_patient(db, data, user_id):
    """Add a patient and give it a readable code such as P-0007. Returns the new id."""
    columns = ", ".join(COLUMNS)
    marks = ", ".join(f":{c}" for c in COLUMNS)
    cursor = db.execute(
        f"INSERT INTO patients (code, created_by, {columns}) VALUES (:code, :created_by, {marks})",
        {**_params(data), "code": f"TMP-{uuid4().hex[:10]}", "created_by": user_id},
    )
    patient_id = cursor.lastrowid
    db.execute("UPDATE patients SET code = ? WHERE id = ?", (f"P-{patient_id:04d}", patient_id))
    db.commit()
    return patient_id


def update_patient(db, patient_id, data):
    assignments = ", ".join(f"{c} = :{c}" for c in COLUMNS)
    db.execute(
        f"UPDATE patients SET {assignments}, updated_at = datetime('now') WHERE id = :id",
        {**_params(data), "id": patient_id},
    )
    db.commit()
