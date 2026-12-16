"""Upload a prescription, read it with OCR, and show what was read (Modules 4 and 5)."""
from pathlib import Path

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template, request,
                   send_from_directory, url_for)

from .auth import login_required
from .db import get_db
from .services import prescription_files, reading

bp = Blueprint("prescriptions", __name__)

LOW_CONFIDENCE = 70  # OCR confidence (0-100) under which a line is flagged for a closer look


def _folder():
    return Path(current_app.config["UPLOAD_FOLDER"])


def _patient_or_404(patient_id):
    row = get_db().execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
    if row is None:
        abort(404)
    return row


def _rx_or_404(rx_id):
    row = get_db().execute(
        """
        SELECT r.*, u.full_name AS uploaded_by_name
          FROM prescriptions r LEFT JOIN users u ON u.id = r.uploaded_by
         WHERE r.id = ?
        """,
        (rx_id,),
    ).fetchone()
    if row is None:
        abort(404)
    return row


def _read(rx_id):
    ok = reading.read_prescription(get_db(), rx_id, _folder(), current_app.config["OCR_ENGINE"])
    return ok


@bp.route("/patients/<int:patient_id>/prescriptions/new", methods=("GET", "POST"))
@login_required
def upload(patient_id):
    patient = _patient_or_404(patient_id)
    conn = get_db()
    allergy_rows = conn.execute(
        "SELECT allergen FROM patient_allergies WHERE patient_id = ? ORDER BY allergen", (patient_id,)
    ).fetchall()
    if request.method == "POST":
        file = request.files.get("prescription")
        try:
            if file is None or not file.filename:
                raise prescription_files.UploadError("Choose a prescription file first.")
            saved = prescription_files.save_upload(file, _folder())
        except prescription_files.UploadError as exc:
            return (
                render_template("prescriptions/upload.html", p=patient, allergies=allergy_rows, error=str(exc)),
                422,
            )
        cursor = conn.execute(
            """
            INSERT INTO prescriptions (patient_id, file_token, original_name, page_count, uploaded_by)
            VALUES (?, ?, ?, ?, ?)
            """,
            (patient_id, saved.token, saved.original_name, saved.pages, g.user["id"]),
        )
        conn.commit()
        rx_id = cursor.lastrowid
        if saved.truncated:
            flash(f"Only the first {prescription_files.MAX_PAGES} pages were kept.", "info")
        if _read(rx_id):
            flash("Prescription read. Check each medicine against the image.", "success")
        else:
            flash("The prescription was saved but could not be read. See the message below.", "error")
        return redirect(url_for("prescriptions.view", rx_id=rx_id))
    return render_template("prescriptions/upload.html", p=patient, allergies=allergy_rows, error=None)


@bp.get("/prescriptions/<int:rx_id>")
@login_required
def view(rx_id):
    rx = _rx_or_404(rx_id)
    conn = get_db()
    patient = conn.execute("SELECT id, code, name, age, sex FROM patients WHERE id = ?", (rx["patient_id"],)).fetchone()
    items = []
    for row in conn.execute(
        "SELECT * FROM prescription_items WHERE prescription_id = ? ORDER BY id", (rx_id,)
    ).fetchall():
        ingredients = conn.execute(
            """
            SELECT d.generic_name, d.drug_class
              FROM prescription_item_drugs pd JOIN drugs d ON d.id = pd.drug_id
             WHERE pd.item_id = ? ORDER BY d.generic_name
            """,
            (row["id"],),
        ).fetchall()
        items.append({**dict(row), "ingredients": ingredients})
    lines = conn.execute(
        """
        SELECT l.*, (SELECT COUNT(*) FROM prescription_items i WHERE i.ocr_line_id = l.id) AS used
          FROM ocr_lines l WHERE l.prescription_id = ? ORDER BY l.page, l.line_no
        """,
        (rx_id,),
    ).fetchall()
    return render_template(
        "prescriptions/view.html", rx=rx, p=patient, items=items, lines=lines, low=LOW_CONFIDENCE
    )


@bp.get("/prescriptions/<int:rx_id>/page/<int:page>")
@login_required
def page_image(rx_id, page):
    rx = _rx_or_404(rx_id)
    if not 1 <= page <= rx["page_count"]:
        abort(404)
    response = send_from_directory(_folder(), f"{rx['file_token']}-{page}.png", mimetype="image/png")
    response.headers["Cache-Control"] = "private, max-age=3600"
    return response


@bp.post("/prescriptions/<int:rx_id>/read")
@login_required
def reread(rx_id):
    rx = _rx_or_404(rx_id)
    if rx["status"] == "verified":
        flash("This prescription is already verified and can't be read again.", "error")
    elif _read(rx_id):
        flash("Prescription read again.", "success")
    else:
        flash("The prescription could not be read. See the message below.", "error")
    return redirect(url_for("prescriptions.view", rx_id=rx_id))


@bp.post("/prescriptions/<int:rx_id>/delete")
@login_required
def delete(rx_id):
    rx = _rx_or_404(rx_id)
    conn = get_db()
    conn.execute("DELETE FROM prescriptions WHERE id = ?", (rx_id,))
    conn.commit()
    prescription_files.delete_pages(_folder(), rx["file_token"], rx["page_count"])
    flash("Prescription deleted.", "success")
    return redirect(url_for("patients.detail", patient_id=rx["patient_id"]))
