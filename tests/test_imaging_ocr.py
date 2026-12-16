import cv2
import numpy as np
import pytest

from app.services import imaging, ocr


def _text_image(angle=0.0):
    image = np.full((600, 900, 3), 255, np.uint8)
    for row in range(6):
        cv2.putText(image, "Tab Glycomet 500 mg 1-0-1", (60, 90 + row * 80), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (0, 0, 0), 3)
    if angle:
        matrix = cv2.getRotationMatrix2D((450, 300), angle, 1.0)
        image = cv2.warpAffine(image, matrix, (900, 600), borderValue=(255, 255, 255))
    return image


@pytest.mark.parametrize("angle", [4.0, -3.0])
def test_skew_is_estimated(angle):
    gray = imaging.to_gray(_text_image(angle))
    assert imaging.estimate_skew(gray) == pytest.approx(-angle, abs=0.6)


def test_straight_page_is_left_alone():
    _, applied = imaging.deskew(imaging.to_gray(_text_image(0.0)))
    assert applied == 0.0


def test_group_boxes_into_lines_orders_words_and_rows():
    boxes = [
        ocr.Box(200, 100, 260, 120, "500", 0.9),
        ocr.Box(10, 102, 90, 122, "Glycomet", 0.8),
        ocr.Box(10, 150, 80, 170, "Telma", 1.0),
        ocr.Box(100, 151, 140, 171, "40", 1.0),
    ]
    lines = ocr.group_boxes_into_lines(boxes)
    assert [l.text for l in lines] == ["Glycomet 500", "Telma 40"]
    assert lines[0].confidence == pytest.approx(85)


def test_group_boxes_empty():
    assert ocr.group_boxes_into_lines([]) == []


def test_engine_resolution(monkeypatch):
    monkeypatch.setattr(ocr, "easyocr_available", lambda: False)
    monkeypatch.setattr(ocr, "tesseract_available", lambda: True)
    assert ocr.resolve_engine("auto") == "tesseract"
    monkeypatch.setattr(ocr, "easyocr_available", lambda: True)
    assert ocr.resolve_engine("auto") == "easyocr"
    assert ocr.resolve_engine("tesseract") == "tesseract"


def test_engine_errors(monkeypatch):
    monkeypatch.setattr(ocr, "easyocr_available", lambda: False)
    monkeypatch.setattr(ocr, "tesseract_available", lambda: False)
    with pytest.raises(ocr.OcrUnavailable):
        ocr.resolve_engine("auto")
    with pytest.raises(ocr.OcrUnavailable):
        ocr.resolve_engine("easyocr")
    with pytest.raises(ocr.OcrUnavailable):
        ocr.resolve_engine("bogus")


@pytest.mark.skipif(not ocr.tesseract_available(), reason="Tesseract is not installed")
def test_tesseract_reads_text():
    lines, engine = ocr.read_page(_text_image(), "tesseract")
    assert engine == "Tesseract"
    assert any("Glycomet" in line.text for line in lines)
