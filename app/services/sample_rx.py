"""Draw synthetic prescription images for testing the reader. No real patient data."""
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

_FONT_CANDIDATES = (
    "DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "arial.ttf", "C:/Windows/Fonts/arial.ttf", "Arial.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
)


def _font(size, bold=False):
    names = _FONT_CANDIDATES
    if bold:
        names = ("DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                 "arialbd.ttf", "C:/Windows/Fonts/arialbd.ttf") + names
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def render(header, patient_line, date_line, doctor, lines, rotate=0.0, noise=0.0, blur=0.0, shade=False, seed=7):
    """Render a prescription as a PIL image."""
    rng = random.Random(seed)
    width, height = 1240, 1000
    image = Image.new("RGB", (width, height), (252, 252, 248))
    draw = ImageDraw.Draw(image)
    draw.text((70, 50), header, font=_font(44, bold=True), fill=(20, 30, 70))
    draw.line((70, 115, width - 70, 115), fill=(20, 30, 70), width=3)
    draw.text((70, 140), patient_line, font=_font(32), fill=(20, 20, 20))
    draw.text((70, 190), date_line, font=_font(32), fill=(20, 20, 20))
    draw.text((70, 270), "Rx", font=_font(60, bold=True), fill=(20, 20, 20))
    y = 360
    for number, text in enumerate(lines, start=1):
        draw.text((90, y), f"{number}. {text}", font=_font(34), fill=(15, 15, 40))
        y += 62
    draw.text((width - 520, height - 120), doctor, font=_font(30), fill=(20, 20, 20))
    if shade:  # a darker corner, like a photo taken under one lamp
        gradient = Image.linear_gradient("L").resize((width, height))
        image = Image.composite(image, Image.new("RGB", image.size, (200, 200, 195)), gradient.point(lambda v: 255 - v // 3))
    if rotate:
        image = image.rotate(rotate, resample=Image.BICUBIC, expand=False, fillcolor=(235, 235, 230))
    if blur:
        image = image.filter(ImageFilter.GaussianBlur(blur))
    if noise:
        pixels = image.load()
        for _ in range(int(width * height * noise)):
            x, y = rng.randrange(width), rng.randrange(height)
            v = rng.randrange(60, 200)
            pixels[x, y] = (v, v, v)
    return image


SAMPLES = {
    "prescription_ravi_clean": {
        "kwargs": dict(
            header="City Diabetes Clinic (demo)",
            patient_line="Patient: Ravi Kumar (demo)   Age 58 / M",
            date_line="Date: 15/12/2026",
            doctor="Dr. Anita Rao, MD",
            lines=[
                "Tab Glycomet 500 mg 1-0-1 x 30 days",
                "Tab Amaryl M 1 mg 1-0-0 x 30 days",
                "Tab Augmentin 625 mg 1-0-1 x 5 days",
                "Tab Telma 40 mg 0-0-1 x 30 days",
                "Tab Ecosprin AV 75 mg 0-1-0 x 30 days",
            ],
        ),
    },
    "prescription_lakshmi_tilted": {
        "kwargs": dict(
            header="City Diabetes Clinic (demo)",
            patient_line="Patient: Lakshmi Devi (demo)   Age 66 / F",
            date_line="Date: 15/12/2026",
            doctor="Dr. Anita Rao, MD",
            lines=[
                "Tab Cardace 5 mg 1-0-0 x 30 days",
                "Tab Telma 40 mg 1-0-0 x 30 days",
                "Tab Brufen 400 mg SOS",
                "Tab Ecosprin 75 mg 0-1-0 x 30 days",
                "Tab Lasix 40 mg 1-0-0 x 30 days",
                "Tab Aldactone 25 mg 1-0-0 x 30 days",
                "Inj Mixtard 20 units BD",
            ],
            rotate=3.5, noise=0.004, blur=0.6, shade=True,
        ),
    },
}


def make_samples(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for name, spec in SAMPLES.items():
        path = folder / f"{name}.png"
        render(**spec["kwargs"]).save(path)
        written.append(path)
    return written
