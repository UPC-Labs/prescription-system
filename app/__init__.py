import os

from flask import Flask, render_template

from . import auth, db, drugs, main, patients, prescriptions, security
from .services.prescription_parser import describe_frequency

ERRORS = {
    400: ("Request not accepted", "The form could not be verified. Reload the page and try again."),
    403: ("Not allowed", "Your role does not have access to this page."),
    404: ("Page not found", "This page does not exist or has moved."),
    413: ("File too large", "Prescription files can be up to 16 MB. Choose a smaller file or a lower-resolution photo."),
}


def _num(value):
    """Format a number for display. Empty values become a dash."""
    if value is None or value == "":
        return "—"
    try:
        return f"{float(value):g}"
    except (TypeError, ValueError):
        return str(value)


def _register_errors(app):
    for code, (title, message) in ERRORS.items():

        def handler(error, code=code, title=title, message=message):
            return render_template("errors/error.html", code=code, title=title, message=message), code

        app.register_error_handler(code, handler)


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-change-me"),
        DATABASE=os.path.join(app.instance_path, "app.db"),
        DEMO_HINT=os.environ.get("DEMO_HINT", "1") == "1",
        APP_NAME="DiaRx",
        SESSION_COOKIE_SAMESITE="Lax",
        MAX_CONTENT_LENGTH=16 * 1024 * 1024,
        UPLOAD_FOLDER=os.path.join(app.instance_path, "uploads"),
        OCR_ENGINE=os.environ.get("OCR_ENGINE", "auto"),  # auto, easyocr or tesseract
    )
    if test_config:
        app.config.update(test_config)
    os.makedirs(app.instance_path, exist_ok=True)

    app.jinja_env.globals["app_name"] = app.config["APP_NAME"]
    app.jinja_env.filters["num"] = _num
    app.jinja_env.filters["freq_label"] = describe_frequency

    db.init_app(app)
    security.init_app(app)
    app.register_blueprint(auth.bp)
    app.register_blueprint(main.bp)
    app.register_blueprint(patients.bp)
    app.register_blueprint(drugs.bp)
    app.register_blueprint(prescriptions.bp)
    _register_errors(app)
    return app
