import sqlite3

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .auth import login_required, role_required
from .db import get_db
from .services import allergies, patient_form, patient_store

bp = Blueprint("patients", __name__, url_prefix="/patients")


def _like(text):
    escaped = text.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
    return f"%{escaped}%"


def _get_or_404(patient_id):
    row = get_db().execute(
        """
        SELECT p.*, u.full_name AS created_by_name
          FROM patients p LEFT JOIN users u ON u.id = p.created_by
         WHERE p.id = ?
        """,
        (patient_id,),
    ).fetchone()
    if row is None:
        abort(404)
    return row


@bp.get("/")
@login_required
def index():
    q = request.args.get("q", "").strip()[:80]
    sql = """
        SELECT p.id, p.code, p.name, p.age, p.sex, p.hba1c, p.egfr,
               p.heart_failure, p.ascvd, p.ckd, p.hypertension, p.dyslipidemia,
               (SELECT COUNT(*) FROM patient_allergies a WHERE a.patient_id = p.id) AS allergy_count
          FROM patients p
    """
    params = []
    if q:
        sql += " WHERE p.name LIKE ? ESCAPE '\\' OR p.code LIKE ? ESCAPE '\\'"
        params = [_like(q), _like(q)]
    sql += " ORDER BY p.id DESC"
    rows = get_db().execute(sql, params).fetchall()
    patients = [
        {**dict(r), "conditions": patient_form.condition_labels(r)} for r in rows
    ]
    return render_template("patients/list.html", patients=patients, q=q)


@bp.route("/new", methods=("GET", "POST"))
@role_required("doctor")
def create():
    if request.method == "POST":
        data, errors = patient_form.parse(request.form)
        if not errors:
            patient_id = patient_store.insert_patient(get_db(), data, g.user["id"])
            flash("Patient added.", "success")
            return redirect(url_for("patients.detail", patient_id=patient_id))
        return (
            render_template(
                "patients/form.html", values=request.form.to_dict(), errors=errors, editing=False, patient=None
            ),
            422,
        )
    return render_template("patients/form.html", values={}, errors={}, editing=False, patient=None)


@bp.get("/<int:patient_id>")
@login_required
def detail(patient_id):
    patient = _get_or_404(patient_id)
    conn = get_db()
    rows = conn.execute(
        "SELECT id, allergen, reaction FROM patient_allergies WHERE patient_id = ? ORDER BY allergen",
        (patient_id,),
    ).fetchall()
    allergy_items = [
        {"id": r["id"], "allergen": r["allergen"], "reaction": r["reaction"], "rules": allergies.resolve(conn, r["allergen"])}
        for r in rows
    ]
    prescriptions = conn.execute(
        """
        SELECT r.id, r.status, r.original_name, r.uploaded_at, r.page_count,
               (SELECT COUNT(*) FROM prescription_items i WHERE i.prescription_id = r.id) AS item_count
          FROM prescriptions r WHERE r.patient_id = ? ORDER BY r.id DESC
        """,
        (patient_id,),
    ).fetchall()
    return render_template(
        "patients/detail.html",
        p=patient,
        prescriptions=prescriptions,
        allergies=allergy_items,
        known_terms=allergies.known_terms(conn),
        bmi=patient_form.bmi(patient["weight_kg"], patient["height_cm"]),
        conditions=patient_form.condition_labels(patient),
    )


@bp.route("/<int:patient_id>/edit", methods=("GET", "POST"))
@role_required("doctor")
def edit(patient_id):
    patient = _get_or_404(patient_id)
    if request.method == "POST":
        data, errors = patient_form.parse(request.form)
        if not errors:
            patient_store.update_patient(get_db(), patient_id, data)
            flash("Changes saved.", "success")
            return redirect(url_for("patients.detail", patient_id=patient_id))
        return (
            render_template(
                "patients/form.html", values=request.form.to_dict(), errors=errors, editing=True, patient=patient
            ),
            422,
        )
    return render_template(
        "patients/form.html", values=patient_form.values_from_row(patient), errors={}, editing=True, patient=patient
    )


@bp.post("/<int:patient_id>/allergies")
@role_required("doctor")
def add_allergy(patient_id):
    _get_or_404(patient_id)
    allergen = " ".join(request.form.get("allergen", "").split())
    reaction = " ".join(request.form.get("reaction", "").split())
    if not allergen:
        flash("Enter what the patient is allergic to.", "error")
    elif len(allergen) > 60 or len(reaction) > 120:
        flash("Allergy text is too long. Keep the allergen under 60 and the reaction under 120 characters.", "error")
    else:
        conn = get_db()
        try:
            conn.execute(
                "INSERT INTO patient_allergies (patient_id, allergen, reaction) VALUES (?, ?, ?)",
                (patient_id, allergen, reaction or None),
            )
            conn.commit()
            flash(f"Added allergy: {allergen}.", "success")
        except sqlite3.IntegrityError:
            flash(f"{allergen} is already recorded for this patient.", "info")
    return redirect(url_for("patients.detail", patient_id=patient_id) + "#allergies")


@bp.post("/<int:patient_id>/allergies/<int:allergy_id>/delete")
@role_required("doctor")
def delete_allergy(patient_id, allergy_id):
    _get_or_404(patient_id)
    conn = get_db()
    conn.execute("DELETE FROM patient_allergies WHERE id = ? AND patient_id = ?", (allergy_id, patient_id))
    conn.commit()
    flash("Allergy removed.", "success")
    return redirect(url_for("patients.detail", patient_id=patient_id) + "#allergies")
