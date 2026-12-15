from app.services.demo import DEMO_PATIENTS, ensure_demo_patients
from app.services.users import ensure_demo_users


def test_demo_patients_load_and_are_not_added_twice(db):
    doctor_id = ensure_demo_users(db)["doctor"]
    assert ensure_demo_patients(db, doctor_id) == len(DEMO_PATIENTS)
    assert ensure_demo_patients(db, doctor_id) == 0
    assert db.execute("SELECT COUNT(*) FROM patients").fetchone()[0] == len(DEMO_PATIENTS)
    # Flags the demo record leaves out are stored as 0, not NULL.
    row = db.execute("SELECT heart_failure, ckd FROM patients WHERE name LIKE 'Arjun%'").fetchone()
    assert (row["heart_failure"], row["ckd"]) == (0, 0)
    assert db.execute("SELECT COUNT(*) FROM patient_allergies").fetchone()[0] == 3


def test_setup_command_runs_end_to_end(app):
    runner = app.test_cli_runner()
    result = runner.invoke(args=["setup"])
    assert result.exit_code == 0, result.output
    assert "doctor / doctor123" in result.output
    again = runner.invoke(args=["setup"])  # safe to repeat
    assert again.exit_code == 0, again.output
