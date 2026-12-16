"""Clean up a prescription photo before it goes to the OCR engine.

Phone photos are tilted, unevenly lit and sometimes small. Straightening the page
and fixing contrast helps both engines; only Tesseract also wants a black-and-white page.
"""
import cv2
import numpy as np


def to_gray(image):
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image


def _rotate(image, angle, fill):
    height, width = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
    return cv2.warpAffine(
        image, matrix, (width, height), flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT, borderValue=fill,
    )


def estimate_skew(gray, limit=10.0):
    """Tilt of the text in degrees, found by testing which rotation makes the text rows sharpest."""
    height, width = gray.shape[:2]
    scale = 900 / max(height, width)
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else gray
    _, ink = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)

    def sharpness(angle):
        rows = _rotate(ink, angle, 0).sum(axis=1, dtype=np.float64)
        return float(np.var(rows))

    coarse = max(np.arange(-limit, limit + 0.01, 0.5), key=sharpness)
    fine = max(np.arange(coarse - 0.5, coarse + 0.51, 0.1), key=sharpness)
    return round(float(fine), 1)


def deskew(gray, limit=10.0, min_angle=0.3):
    """Return (straightened image, angle applied). Tiny tilts are left alone."""
    angle = estimate_skew(gray, limit)
    if abs(angle) < min_angle:
        return gray, 0.0
    return _rotate(gray, angle, 255), angle


def _upscale(gray, target_width):
    width = gray.shape[1]
    if width >= target_width:
        return gray
    factor = min(target_width / width, 3.0)
    return cv2.resize(gray, None, fx=factor, fy=factor, interpolation=cv2.INTER_CUBIC)


def flatten_lighting(gray):
    """Divide out uneven lighting (shadows, a darker corner) so the page background is evenly white."""
    background = cv2.medianBlur(gray, 51)
    return cv2.divide(gray, background, scale=255)


def prepare_for_tesseract(image):
    gray = _upscale(to_gray(image), 1800)
    gray, _angle = deskew(gray)
    gray = flatten_lighting(gray)
    gray = cv2.medianBlur(gray, 5)  # removes speckle noise from phone cameras and scans
    _, page = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return page


def prepare_for_easyocr(image):
    gray = _upscale(to_gray(image), 1200)
    gray, _angle = deskew(gray)
    return cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
