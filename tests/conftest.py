import pytest

from app import create_app
from app.db import DATA_DIR, get_db, init_db
from app.services.seed import seed_knowledge_base
from app.services.users import ensure_demo_users

TOKEN = "test-token"


class Browser:
    """A test client that sends a valid CSRF token with every POST."""

    def __init__(self, client):
        self.client = client

    def get(self, url, **kwargs):
        return self.client.get(url, **kwargs)

    def post(self, url, data=None, **kwargs):
        with self.client.session_transaction() as session:
            session["_csrf"] = TOKEN
        payload = dict(data or {})
        payload.setdefault("_csrf", TOKEN)
        return self.client.post(url, data=payload, **kwargs)

    def login(self, username, password):
        return self.post("/login", {"username": username, "password": password})


@pytest.fixture
def app(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE": str(tmp_path / "test.db"),
            "SECRET_KEY": "test-key",
            "DEMO_HINT": False,
        }
    )
    with app.app_context():
        init_db()
        conn = get_db()
        seed_knowledge_base(conn, DATA_DIR)
        conn.commit()
        ensure_demo_users(conn)
    return app


@pytest.fixture
def db(app):
    with app.app_context():
        yield get_db()


@pytest.fixture
def anon(app):
    return Browser(app.test_client())


@pytest.fixture
def doctor(app):
    browser = Browser(app.test_client())
    browser.login("doctor", "doctor123")
    return browser


@pytest.fixture
def pharmacist(app):
    browser = Browser(app.test_client())
    browser.login("pharmacist", "pharmacist123")
    return browser


VALID_PATIENT = {
    "name": "Test Patient",
    "age": "55",
    "sex": "M",
    "weight_kg": "80",
    "height_cm": "170",
    "hba1c": "8.1",
    "egfr": "70",
    "bp_systolic": "130",
    "bp_diastolic": "80",
    "hypertension": "on",
}
