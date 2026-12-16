"""Check an uploaded prescription and turn it into page images.

Whatever is uploaded (JPG, PNG or PDF) is stored as one PNG per page. The original
file is not kept: less patient data on disk, and one format for every later step.
"""
import io
import uuid
from collections import namedtuple
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.utils import secure_filename

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".pdf"}
MAX_PAGES = 5
MAX_SIDE = 3000  # pixels; larger photos are scaled down
Image.MAX_IMAGE_PIXELS = 40_000_000  # refuse decompression bombs

Saved = namedtuple("Saved", "token pages original_name truncated")


class UploadError(ValueError):
    """A problem with the uploaded file. The message is safe to show the user."""


def _pages_from_pdf(data):
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise UploadError("PDF files need the pypdfium2 package. Run: pip install pypdfium2") from exc
    try:
        document = pdfium.PdfDocument(data)
        total = len(document)
        images = [document[i].render(scale=2).to_pil() for i in range(min(total, MAX_PAGES))]
    except Exception as exc:  # pdfium raises its own error types
        raise UploadError("This PDF could not be opened. Try saving it again, or upload a photo instead.") from exc
    if not images:
        raise UploadError("This PDF has no pages.")
    return images, total


def _page_from_image(data):
    try:
        Image.open(io.BytesIO(data)).verify()
        image = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
        image.load()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise UploadError("This file is not a readable image. Upload a JPG, PNG or PDF.") from exc
    return [image], 1


def save_upload(storage, folder):
    """Validate an uploaded file and write its pages into `folder`. Returns Saved."""
    name = secure_filename(storage.filename or "")
    extension = Path(name).suffix.lower()
    if not name or extension not in ALLOWED_EXTENSIONS:
        raise UploadError("Choose a JPG, PNG or PDF file.")
    data = storage.read()
    if not data:
        raise UploadError("The file is empty.")
    if extension == ".pdf":
        if not data.startswith(b"%PDF"):
            raise UploadError("This file is not a real PDF.")
        images, total = _pages_from_pdf(data)
    else:
        images, total = _page_from_image(data)

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex
    for number, image in enumerate(images, start=1):
        image = image.convert("RGB")
        if max(image.size) > MAX_SIDE:
            image.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
        image.save(folder / f"{token}-{number}.png")
    return Saved(token, len(images), name, total > MAX_PAGES)


def page_path(folder, token, page):
    return Path(folder) / f"{token}-{page}.png"


def delete_pages(folder, token, page_count):
    for number in range(1, page_count + 1):
        page_path(folder, token, number).unlink(missing_ok=True)
