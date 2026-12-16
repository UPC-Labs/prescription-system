import utils.http_session
import utils.transport
import utils.session
from datetime import datetime

from flask import Blueprint, render_template

from .auth import login_required
from .db import get_db

bp = Blueprint("main", __name__)

# The eight steps of the workflow. Status changes as modules are built.
WORKFLOW = (
    {"title": "Patient data", "blurb": "History, labs and allergies", "module": "Module 3", "status": "available"},
    {"title": "Suggestions", "blurb": "Guideline options for the doctor", "module": "Module 8", "status": "planned"},
    {"title": "Prescription", "blurb": "Doctor writes the final one", "module": "Module 8", "status": "planned"},
    {"title": "Upload and OCR", "blurb": "Read the prescription image", "module": "Modules 4 and 5", "status": "available"},
    {"title": "Verification", "blurb": "Pharmacist confirms what was read", "module": "Module 6", "status": "next"},
    {"title": "Safety check", "blurb": "Interactions, duplicates, allergies", "module": "Module 7", "status": "planned"},
    {"title": "Comparison and report", "blurb": "Changes since last time, as PDF", "module": "Modules 9 and 10", "status": "planned"},
    {"title": "Clinician review", "blurb": "The doctor decides", "module": "Module 10", "status": "planned"},
)

STATUS_LABEL = {"available": "Available", "next": "Up next", "planned": "Planned"}


def _greeting():
    hour = datetime.now().hour
    if hour < 12:
        return "Good morning"
    if hour < 17:
        return "Good afternoon"
    return "Good evening"


@bp.get("/")
@login_required
def index():
    conn = get_db()
    figures = {
        "patients": conn.execute("SELECT COUNT(*) FROM patients").fetchone()[0],
        "drugs": conn.execute("SELECT COUNT(*) FROM drugs").fetchone()[0],
        "brands": conn.execute("SELECT COUNT(*) FROM brands").fetchone()[0],
        "interactions": conn.execute("SELECT COUNT(*) FROM interactions").fetchone()[0],
    }
    recent = conn.execute(
        "SELECT id, code, name, age, sex, hba1c, egfr FROM patients ORDER BY id DESC LIMIT 5"
    ).fetchall()
    available = sum(1 for step in WORKFLOW if step["status"] == "available")
    next_step = next((step["title"] for step in WORKFLOW if step["status"] == "next"), None)
    return render_template(
        "main/dashboard.html",
        greeting=_greeting(),
        figures=figures,
        recent=recent,
        steps=WORKFLOW,
        status_label=STATUS_LABEL,
        available=available,
        next_step=next_step,
    )
