def test_pages_require_login(anon):
    for url in ("/", "/patients/", "/drugs/", "/patients/new"):
        response = anon.get(url)
        assert response.status_code == 302
        assert "/login" in response.headers["Location"]


def test_login_page_renders(anon):
    response = anon.get("/login")
    assert response.status_code == 200
    assert b"Sign in" in response.data


def test_wrong_password_is_rejected(anon):
    response = anon.login("doctor", "not-the-password")
    assert response.status_code == 401
    assert b"Username or password is incorrect." in response.data


def test_unknown_user_gets_the_same_message(anon):
    response = anon.login("nobody", "whatever123")
    assert response.status_code == 401
    assert b"Username or password is incorrect." in response.data


def test_login_and_dashboard(doctor):
    response = doctor.get("/")
    assert response.status_code == 200
    assert b"Prescription workflow" in response.data
    assert b"Dr. Anita Rao" in response.data


def test_login_follows_safe_next_only(anon):
    response = anon.post("/login", {"username": "doctor", "password": "doctor123", "next": "/patients/"})
    assert response.headers["Location"].endswith("/patients/")


def test_login_ignores_offsite_next(app):
    from tests.conftest import Browser

    for target in ("//evil.example.com", "https://evil.example.com", "/\\evil.example.com"):
        browser = Browser(app.test_client())
        response = browser.post("/login", {"username": "doctor", "password": "doctor123", "next": target})
        assert response.status_code == 302
        assert response.headers["Location"] == "/"


def test_post_without_csrf_token_is_rejected(app):
    client = app.test_client()
    response = client.post("/login", data={"username": "doctor", "password": "doctor123"})
    assert response.status_code == 400


def test_logout_needs_post_and_clears_session(doctor):
    assert doctor.get("/logout").status_code == 405
    response = doctor.post("/logout")
    assert response.status_code == 302
    assert doctor.get("/patients/").status_code == 302


def test_pharmacist_cannot_add_patients(pharmacist):
    assert pharmacist.get("/patients/new").status_code == 403
    assert pharmacist.post("/patients/new", {"name": "X", "age": "40", "sex": "M"}).status_code == 403
