import io

import pytest
from PIL import Image

from app.services import ocr, prescription_files, sample_rx
from tests.conftest import VALID_PATIENT


def png_bytes(size=(400, 300)):
    buffer = io.BytesIO()
    Image.new("RGB", size, "white").save(buffer, "PNG")
    return buffer.getvalue()


FAKE_LINES = [
    ocr.OcrLine("Patient: Test (demo)", 90),
    ocr.OcrLine("1. Tab Glycomet 500 mg 1-0-1 x 30 days", 95),
    ocr.OcrLine("2. Tab Telma 40 mg 0-0-1 x 30 days", 55),
]


@pytest.fixture
def fake_ocr(monkeypatch):
    monkeypatch.setattr(ocr, "read_page", lambda image, engine="auto": (list(FAKE_LINES), "Tesseract"))


@pytest.fixture
def folder(app, tmp_path):
    app.config["UPLOAD_FOLDER"] = str(tmp_path / "uploads")
    return tmp_path / "uploads"


@pytest.fixture
def patient_id(doctor):
    response = doctor.post("/patients/new", VALID_PATIENT)
    return int(response.headers["Location"].rstrip("/").split("/")[-1])


def upload(browser, patient_id, data=None, name="rx.png", content=None):
    content = png_bytes() if content is None else content
    return browser.post(
        f"/patients/{patient_id}/prescriptions/new",
        {"prescription": (io.BytesIO(content), name)},
        content_type="multipart/form-data",
    )


def test_login_required(anon, patient_id):
    assert anon.get(f"/patients/{patient_id}/prescriptions/new").status_code == 302


def test_upload_page_shows_for_pharmacist(pharmacist, patient_id):
    assert pharmacist.get(f"/patients/{patient_id}/prescriptions/new").status_code == 200


def test_upload_reads_and_stores(pharmacist, patient_id, fake_ocr, folder, db):
    response = upload(pharmacist, patient_id)
    assert response.status_code == 302
    rx = db.execute("SELECT * FROM prescriptions").fetchone()
    assert rx["status"] == "read" and rx["ocr_engine"] == "Tesseract"
    assert (folder / f"{rx['file_token']}-1.png").exists()
    items = db.execute("SELECT * FROM prescription_items ORDER BY id").fetchall()
    assert [i["matched_name"] for i in items] == ["Glycomet", "Telma"]
    assert db.execute("SELECT COUNT(*) FROM ocr_lines").fetchone()[0] == 3
    assert db.execute("SELECT COUNT(*) FROM prescription_item_drugs").fetchone()[0] == 2


def test_view_shows_medicines_and_flags(pharmacist, patient_id, fake_ocr, folder, db):
    upload(pharmacist, patient_id)
    rx_id = db.execute("SELECT id FROM prescriptions").fetchone()[0]
    page = pharmacist.get(f"/prescriptions/{rx_id}").get_data(as_text=True)
    assert "Glycomet" in page and "Exact match" in page
    assert "Blurry text" in page  # the 55% line
    assert "1 morning, 1 night" in page


def test_page_image_served_and_bounds(pharmacist, patient_id, fake_ocr, folder, db):
    upload(pharmacist, patient_id)
    rx_id = db.execute("SELECT id FROM prescriptions").fetchone()[0]
    ok = pharmacist.get(f"/prescriptions/{rx_id}/page/1")
    assert ok.status_code == 200 and ok.mimetype == "image/png"
    assert pharmacist.get(f"/prescriptions/{rx_id}/page/2").status_code == 404
    assert pharmacist.get(f"/prescriptions/{rx_id}/page/0").status_code == 404


def test_page_image_requires_login(anon, pharmacist, patient_id, fake_ocr, folder, db):
    upload(pharmacist, patient_id)
    rx_id = db.execute("SELECT id FROM prescriptions").fetchone()[0]
    assert anon.get(f"/prescriptions/{rx_id}/page/1").status_code == 302


def test_engine_missing_keeps_the_file(pharmacist, patient_id, folder, db, monkeypatch):
    def boom(image, engine="auto"):
        raise ocr.OcrUnavailable("No OCR engine found.")

    monkeypatch.setattr(ocr, "read_page", boom)
    upload(pharmacist, patient_id)
    rx = db.execute("SELECT * FROM prescriptions").fetchone()
    assert rx["status"] == "failed" and "No OCR engine" in rx["error"]
    rx_id = rx["id"]
    page = pharmacist.get(f"/prescriptions/{rx_id}").get_data(as_text=True)
    assert "Could not read this file" in page and "No OCR engine found." in page


def test_read_again_after_fixing_engine(pharmacist, patient_id, folder, db, monkeypatch):
    monkeypatch.setattr(ocr, "read_page", lambda i, e="auto": (_ for _ in ()).throw(ocr.OcrUnavailable("x")))
    upload(pharmacist, patient_id)
    rx_id = db.execute("SELECT id FROM prescriptions").fetchone()[0]
    monkeypatch.setattr(ocr, "read_page", lambda i, e="auto": (list(FAKE_LINES), "Tesseract"))
    pharmacist.post(f"/prescriptions/{rx_id}/read")
    assert db.execute("SELECT status FROM prescriptions").fetchone()[0] == "read"
    # Reading twice must not duplicate rows.
    pharmacist.post(f"/prescriptions/{rx_id}/read")
    assert db.execute("SELECT COUNT(*) FROM prescription_items").fetchone()[0] == 2


def test_verified_prescription_cannot_be_reread(pharmacist, patient_id, fake_ocr, folder, db):
    upload(pharmacist, patient_id)
    db.execute("UPDATE prescriptions SET status = 'verified'")
    db.commit()
    rx_id = db.execute("SELECT id FROM prescriptions").fetchone()[0]
    pharmacist.post(f"/prescriptions/{rx_id}/read")
    assert db.execute("SELECT status FROM prescriptions").fetchone()[0] == "verified"


@pytest.mark.parametrize(
    "name, content",
    [("rx.txt", b"hello"), ("rx.png", b"not an image"), ("rx.pdf", b"not a pdf"), ("rx.png", b"")],
)
def test_invalid_files_rejected(pharmacist, patient_id, fake_ocr, folder, db, name, content):
    assert upload(pharmacist, patient_id, name=name, content=content).status_code == 422
    assert db.execute("SELECT COUNT(*) FROM prescriptions").fetchone()[0] == 0


def test_no_file_chosen(pharmacist, patient_id, fake_ocr, folder):
    response = pharmacist.post(f"/patients/{patient_id}/prescriptions/new", {}, content_type="multipart/form-data")
    assert response.status_code == 422
    assert "Choose a prescription file" in response.get_data(as_text=True)


def test_too_large_upload(app, pharmacist, patient_id, fake_ocr, folder):
    app.config["MAX_CONTENT_LENGTH"] = 1000
    response = upload(pharmacist, patient_id, content=png_bytes((600, 600)))
    assert response.status_code == 413
    assert "File too large" in response.get_data(as_text=True)


def test_pdf_upload(pharmacist, patient_id, fake_ocr, folder, db):
    pytest.importorskip("pypdfium2")
    buffer = io.BytesIO()
    Image.new("RGB", (300, 400), "white").save(buffer, "PDF")
    response = upload(pharmacist, patient_id, name="rx.pdf", content=buffer.getvalue())
    assert response.status_code == 302
    assert db.execute("SELECT page_count FROM prescriptions").fetchone()[0] == 1


def test_delete_removes_files_and_rows(pharmacist, patient_id, fake_ocr, folder, db):
    upload(pharmacist, patient_id)
    rx = db.execute("SELECT * FROM prescriptions").fetchone()
    pharmacist.post(f"/prescriptions/{rx['id']}/delete")
    assert not (folder / f"{rx['file_token']}-1.png").exists()
    for table in ("prescriptions", "ocr_lines", "prescription_items", "prescription_item_drugs"):
        assert db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0


def test_patient_page_lists_prescriptions(pharmacist, patient_id, fake_ocr, folder):
    upload(pharmacist, patient_id)
    page = pharmacist.get(f"/patients/{patient_id}").get_data(as_text=True)
    assert "rx.png" in page


def test_unknown_prescription_404(pharmacist):
    assert pharmacist.get("/prescriptions/999").status_code == 404


def test_saved_pages_are_pngs_only(tmp_path):
    class Upload:
        filename = "../../evil name!.png"

        def read(self):
            return png_bytes()

    saved = prescription_files.save_upload(Upload(), tmp_path)
    assert [p.name for p in tmp_path.iterdir()] == [f"{saved.token}-1.png"]


@pytest.mark.skipif(not ocr.tesseract_available(), reason="Tesseract is not installed")
@pytest.mark.parametrize(
    "name, expected",
    [
        ("prescription_ravi_clean", ["Glycomet", "Amaryl M", "Augmentin", "Telma", "Ecosprin AV"]),
        ("prescription_lakshmi_tilted", ["Cardace", "Telma", "Brufen", "Ecosprin", "Lasix", "Aldactone", "Mixtard"]),
    ],
)
def test_end_to_end_with_real_tesseract(pharmacist, patient_id, folder, db, tmp_path, name, expected):
    sample_rx.make_samples(tmp_path)
    path = tmp_path / f"{name}.png"
    upload(pharmacist, patient_id, name=path.name, content=path.read_bytes())
    items = db.execute("SELECT * FROM prescription_items ORDER BY id").fetchall()
    assert [i["matched_name"] for i in items] == expected
    assert all(i["match_exact"] and i["dose"] and i["frequency"] for i in items[:4])
