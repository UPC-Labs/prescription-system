"""Read a stored prescription: OCR every page, then parse the lines into medicines."""
import logging
import time

from . import ocr, prescription_files, prescription_parser

log = logging.getLogger(__name__)


def _fail(db, rx_id, message):
    db.execute("UPDATE prescriptions SET status = 'failed', error = ? WHERE id = ?", (message, rx_id))
    db.commit()


def read_prescription(db, rx_id, folder, engine="auto"):
    """Run OCR and parsing for one prescription. Returns True when it worked.

    Results replace any earlier reading. On failure the prescription is kept with a message.
    """
    rx = db.execute("SELECT * FROM prescriptions WHERE id = ?", (rx_id,)).fetchone()
    if rx is None:
        return False
    started = time.perf_counter()
    found = []  # (page, line number, OcrLine)
    engine_used = None
    try:
        import cv2

        for page in range(1, rx["page_count"] + 1):
            image = cv2.imread(str(prescription_files.page_path(folder, rx["file_token"], page)))
            if image is None:
                raise FileNotFoundError(f"page {page} is missing")
            lines, engine_used = ocr.read_page(image, engine)
            found.extend((page, number, line) for number, line in enumerate(lines, start=1))
    except ocr.OcrUnavailable as exc:
        _fail(db, rx_id, str(exc))
        return False
    except Exception:  # an engine can fail in many ways; the user gets one clear message
        log.exception("Reading prescription %s failed", rx_id)
        _fail(db, rx_id, "This file could not be read. Try a flatter, brighter photo, or upload a PDF.")
        return False

    db.execute("DELETE FROM prescription_items WHERE prescription_id = ?", (rx_id,))
    db.execute("DELETE FROM ocr_lines WHERE prescription_id = ?", (rx_id,))
    stored = []
    for page, number, line in found:
        cursor = db.execute(
            "INSERT INTO ocr_lines (prescription_id, page, line_no, text, confidence) VALUES (?, ?, ?, ?, ?)",
            (rx_id, page, number, line.text, round(line.confidence, 1)),
        )
        stored.append({"id": cursor.lastrowid, "text": line.text, "confidence": round(line.confidence, 1)})

    parsed = prescription_parser.parse_lines(db, stored)
    for item in parsed.items:
        cursor = db.execute(
            """
            INSERT INTO prescription_items
                (prescription_id, ocr_line_id, raw_text, form, name_text, matched_name, matched_kind,
                 match_score, match_exact, dose, frequency, duration, ocr_confidence)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rx_id, item["ocr_line_id"], item["raw_text"], item["form"], item["name_text"],
                item["matched_name"], item["matched_kind"], item["match_score"], item["match_exact"],
                item["dose"], item["frequency"], item["duration"], item["ocr_confidence"],
            ),
        )
        for drug_id in item["drug_ids"]:
            db.execute(
                "INSERT INTO prescription_item_drugs (item_id, drug_id) VALUES (?, ?)",
                (cursor.lastrowid, drug_id),
            )
    db.execute(
        "UPDATE prescriptions SET status = 'read', ocr_engine = ?, ocr_seconds = ?, error = NULL WHERE id = ?",
        (engine_used, round(time.perf_counter() - started, 1), rx_id),
    )
    db.commit()
    return True
