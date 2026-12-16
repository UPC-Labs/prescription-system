"""Read text from a prescription page with EasyOCR or Tesseract.

Both engines return the same thing: a list of OcrLine, top to bottom, each with a
confidence from 0 to 100. Pick one with the OCR_ENGINE setting: auto, easyocr or tesseract.
"auto" uses EasyOCR when it is installed, otherwise Tesseract.
"""
import importlib.util
import os
import shutil
import threading
from dataclasses import dataclass
from pathlib import Path


class OcrUnavailable(RuntimeError):
    """No usable OCR engine. The message says how to fix it."""


@dataclass
class OcrLine:
    text: str
    confidence: float
    top: int = 0
    left: int = 0


@dataclass
class Box:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str
    conf: float  # 0 to 1


# ---------------------------------------------------------------- engine discovery

_WINDOWS_TESSERACT = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
)


def tesseract_command():
    configured = os.environ.get("TESSERACT_CMD")
    if configured and Path(configured).exists():
        return configured
    found = shutil.which("tesseract")
    if found:
        return found
    for candidate in _WINDOWS_TESSERACT:
        if Path(candidate).exists():
            return candidate
    return None


def tesseract_available():
    return tesseract_command() is not None and importlib.util.find_spec("pytesseract") is not None


def easyocr_available():
    return importlib.util.find_spec("easyocr") is not None


def resolve_engine(preference="auto"):
    choice = (preference or "auto").lower()
    if choice not in ("auto", "easyocr", "tesseract"):
        raise OcrUnavailable(f"Unknown OCR engine '{preference}'. Use auto, easyocr or tesseract.")
    if choice == "easyocr":
        if easyocr_available():
            return "easyocr"
        raise OcrUnavailable("EasyOCR is not installed. Run: pip install easyocr")
    if choice == "tesseract":
        if tesseract_available():
            return "tesseract"
        raise OcrUnavailable(
            "Tesseract is not installed. Install it and `pip install pytesseract`, "
            "or set TESSERACT_CMD to its path (see the README)."
        )
    if easyocr_available():
        return "easyocr"
    if tesseract_available():
        return "tesseract"
    raise OcrUnavailable(
        "No OCR engine found. Install EasyOCR (pip install easyocr) or Tesseract (see the README), then press Read again."
    )


# ---------------------------------------------------------------- grouping boxes into lines

def group_boxes_into_lines(boxes):
    """Merge word or phrase boxes that sit on the same row into lines, left to right."""
    boxes = [b for b in boxes if b.text]
    if not boxes:
        return []
    heights = sorted(b.y1 - b.y0 for b in boxes)
    typical = max(heights[len(heights) // 2], 1.0)
    rows = []  # each row: {"cy": running mean of centres, "boxes": [...]}
    for box in sorted(boxes, key=lambda b: (b.y0 + b.y1) / 2):
        centre = (box.y0 + box.y1) / 2
        if rows and abs(centre - rows[-1]["cy"]) <= 0.6 * typical:
            row = rows[-1]
            row["boxes"].append(box)
            row["cy"] = sum((b.y0 + b.y1) / 2 for b in row["boxes"]) / len(row["boxes"])
        else:
            rows.append({"cy": centre, "boxes": [box]})
    lines = []
    for row in rows:
        ordered = sorted(row["boxes"], key=lambda b: b.x0)
        lines.append(
            OcrLine(
                text=" ".join(b.text for b in ordered),
                confidence=100 * sum(b.conf for b in ordered) / len(ordered),
                top=int(min(b.y0 for b in ordered)),
                left=int(min(b.x0 for b in ordered)),
            )
        )
    return lines


# ---------------------------------------------------------------- Tesseract

def _read_tesseract(image):
    import pytesseract

    from . import imaging

    pytesseract.pytesseract.tesseract_cmd = tesseract_command()
    prepared = imaging.prepare_for_tesseract(image)
    data = pytesseract.image_to_data(
        prepared, lang="eng", config="--oem 3 --psm 6",
        output_type=pytesseract.Output.DICT, timeout=120,
    )
    grouped = {}
    for i, raw in enumerate(data["text"]):
        text = (raw or "").strip()
        try:
            conf = float(data["conf"][i])
        except (TypeError, ValueError):
            conf = -1
        if not text or conf < 0:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        entry = grouped.setdefault(
            key, {"words": [], "confs": [], "top": data["top"][i], "left": data["left"][i]}
        )
        entry["words"].append((data["left"][i], text))
        entry["confs"].append(conf)
        entry["top"] = min(entry["top"], data["top"][i])
        entry["left"] = min(entry["left"], data["left"][i])
    lines = [
        OcrLine(
            text=" ".join(word for _left, word in sorted(e["words"])),
            confidence=sum(e["confs"]) / len(e["confs"]),
            top=e["top"],
            left=e["left"],
        )
        for e in grouped.values()
    ]
    lines.sort(key=lambda line: (line.top, line.left))
    return lines


# ---------------------------------------------------------------- EasyOCR

_easy_lock = threading.Lock()
_easy_reader = None


def _get_easy_reader():
    """Create the reader once. The first call downloads the models, which can take a minute."""
    global _easy_reader
    if _easy_reader is None:
        import easyocr

        _easy_reader = easyocr.Reader(["en"], gpu=False, verbose=False)
    return _easy_reader


def _read_easyocr(image):
    from . import imaging

    prepared = imaging.prepare_for_easyocr(image)
    with _easy_lock:
        results = _get_easy_reader().readtext(prepared)
    boxes = []
    for points, text, conf in results:
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        boxes.append(Box(min(xs), min(ys), max(xs), max(ys), (text or "").strip(), float(conf)))
    return group_boxes_into_lines(boxes)


# ---------------------------------------------------------------- public entry point

def read_page(image, engine="auto"):
    """Read one page (an OpenCV image). Returns (lines, engine name)."""
    name = resolve_engine(engine)
    if name == "easyocr":
        return _read_easyocr(image), "EasyOCR"
    return _read_tesseract(image), "Tesseract"
