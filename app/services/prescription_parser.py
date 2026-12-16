"""Turn OCR lines into structured medicines (Module 5).

A prescription line usually looks like:   1. Tab Glycomet 500 mg 1-0-1 x 30 days
This pulls out the form, the medicine name, dose, how often and for how long, then
matches the name to the drug library. Nothing is confirmed here; a person checks it in Module 6.
"""
import re
from dataclasses import dataclass, field

from .drug_lookup import lookup, normalize

FORMS = {
    "tab": "Tablet", "tabs": "Tablet", "tablet": "Tablet", "tablets": "Tablet", "t": "Tablet",
    "cap": "Capsule", "caps": "Capsule", "capsule": "Capsule", "capsules": "Capsule", "c": "Capsule",
    "inj": "Injection", "injection": "Injection",
    "syp": "Syrup", "syrup": "Syrup", "susp": "Suspension",
    "drop": "Drops", "drops": "Drops", "oint": "Ointment", "ointment": "Ointment",
    "cream": "Cream", "gel": "Gel", "sachet": "Sachet",
}
_FORM_PREFIX = re.compile(r"^(" + "|".join(sorted(FORMS, key=len, reverse=True)) + r")\b\.?\s*", re.IGNORECASE)
_SERIAL = re.compile(r"^\s*\(?\d{1,2}\s*[.)](?!\d)\s*")
_SERIAL_BARE = re.compile(r"^\s*\d{1,2}\s+(?=(?:tabs?|tablets?|caps?|capsules?|inj|injection|syp|syrup)\b)", re.IGNORECASE)

_DOSE = re.compile(
    r"(?<![\w.])(\d+(?:\.\d+)?(?:\s*/\s*\d+(?:\.\d+)?)?)\s*(mg|mcg|µg|ug|gm|g|ml|iu|units?|u)\b",
    re.IGNORECASE,
)
_DURATION = re.compile(
    r"(?:(?:\bx|×|\bfor)\s*)?(\d+)\s*(days?|d|weeks?|wks?|wk|months?|mos?|mo)\b", re.IGNORECASE
)
_FREQ_DASH = re.compile(
    r"(?<!\d)(\d|½|1/2)\s*-\s*(\d|½|1/2)\s*-\s*(\d|½|1/2)(?:\s*-\s*(\d))?(?!\d)"
)
# Checked in order: "once weekly" must win over the plain "daily" rule.
_FREQ_WORDS = (
    (re.compile(r"\b(?:once\s+(?:a\s+)?weekly|once\s+a\s+week|weekly)\b", re.I), "Weekly"),
    (re.compile(r"\b(?:four\s+times\s+(?:a\s+)?(?:day|daily)|qid)\b", re.I), "QID"),
    (re.compile(r"\b(?:thrice\s+(?:a\s+)?(?:day|daily)|three\s+times\s+(?:a\s+)?(?:day|daily)|tds|tid)\b", re.I), "TDS"),
    (re.compile(r"\b(?:twice\s+(?:a\s+)?(?:day|daily)|bd|bid)\b", re.I), "BD"),
    (re.compile(r"\b(?:once\s+(?:a\s+)?(?:day|daily)|od|qd)\b", re.I), "OD"),
    (re.compile(r"\b(?:hs|qhs|nocte|at\s+night|bedtime)\b", re.I), "HS"),
    (re.compile(r"\b(?:sos|prn|as\s+needed|if\s+needed|when\s+needed)\b", re.I), "SOS"),
    (re.compile(r"\bstat\b", re.I), "STAT"),
    (re.compile(r"\bdaily\b", re.I), "OD"),
)
# Words that end the medicine name.
# Lines that describe the patient, date or doctor are never medicines.
_HEADER = re.compile(r"^\W*(?:patient|name|age|sex|date|dr|doctor|reg|regn|address|phone|ph|clinic|hospital|diagnosis|dx|weight|wt|bp)\b", re.IGNORECASE)
_NOISE = re.compile(
    r"\b(?:after|before|with|food|meals?|breakfast|lunch|dinner|morning|evening|night|daily|continue|"
    r"empty\s+stomach|if|as|for|x)\b",
    re.IGNORECASE,
)

FREQUENCY_LABELS = {
    "OD": "Once daily", "BD": "Twice daily", "TDS": "Three times daily", "QID": "Four times daily",
    "HS": "At bedtime", "SOS": "Only when needed", "STAT": "Immediately, once", "Weekly": "Once a week",
}


def describe_frequency(code):
    """A plain-words reading of a frequency code, e.g. 1-0-1 becomes '1 morning, 1 night'."""
    if not code:
        return ""
    if code in FREQUENCY_LABELS:
        return FREQUENCY_LABELS[code]
    parts = code.split("-")
    slots = ("morning", "afternoon", "night") if len(parts) == 3 else ("morning", "afternoon", "evening", "night")
    pieces = [f"{p} {slot}" for p, slot in zip(parts, slots) if p != "0"]
    return ", ".join(pieces) if pieces else code


def _unit(unit):
    unit = unit.lower()
    return {"u": "units", "unit": "units", "units": "units", "iu": "IU", "gm": "g",
            "µg": "mcg", "ug": "mcg"}.get(unit, unit)


def _duration_text(count, unit):
    unit = unit.lower()
    word = "day" if unit.startswith("d") else "week" if unit.startswith("w") else "month"
    return f"{count} {word}" + ("" if int(count) == 1 else "s")


def _overlaps(span, spans):
    return any(span[0] < other[1] and other[0] < span[1] for other in spans)


def _extract(text):
    """Find dose, duration and frequency in `text`. Returns (dose, duration, frequency, spans)."""
    spans, dose, duration, frequency = [], None, None, None

    match = _DOSE.search(text)
    if match:
        number = re.sub(r"\s+", "", match.group(1))
        dose = f"{number} {_unit(match.group(2))}"
        spans.append(match.span())

    for match in _DURATION.finditer(text):
        if _overlaps(match.span(), spans):
            continue
        duration = _duration_text(match.group(1), match.group(2))
        spans.append(match.span())
        break

    for match in _FREQ_DASH.finditer(text):
        parts = [p for p in match.groups() if p is not None]
        if all(p in ("½", "1/2") or int(p) <= 4 for p in parts) and not _overlaps(match.span(), spans):
            frequency = "-".join("½" if p == "1/2" else p for p in parts)
            spans.append(match.span())
            break
    if frequency is None:
        for pattern, code in _FREQ_WORDS:
            match = pattern.search(text)
            if match and not _overlaps(match.span(), spans):
                frequency = code
                spans.append(match.span())
                break
    return dose, duration, frequency, spans


@dataclass
class ParseResult:
    items: list = field(default_factory=list)
    skipped: list = field(default_factory=list)  # OCR lines that were not treated as medicines


def parse_line(db, text):
    """Break one OCR line into parts. Returns a dict (not yet matched to a library entry when it has no name)."""
    body = _SERIAL.sub("", text, count=1)
    body = _SERIAL_BARE.sub("", body, count=1)
    form = None
    prefix = _FORM_PREFIX.match(body)
    if prefix:
        form = FORMS[prefix.group(1).lower()]
        body = body[prefix.end():]

    dose, duration, frequency, spans = _extract(body)

    cut = len(body)
    for start, _end in spans:
        cut = min(cut, start)
    digit = re.search(r"\d", body)
    if digit:
        cut = min(cut, digit.start())
    noise = _NOISE.search(body)
    if noise:
        cut = min(cut, noise.start())
    name_text = body[:cut].strip(" .,:;-–—/|()[]'\"")

    matches = lookup(db, name_text, limit=3) if len(normalize(name_text)) >= 3 else []

    # A bare number straight after the name, such as "Telma 40", is a dose with no unit written.
    # Only trusted when this looks like a medicine line, so "Age 58" or "Date 15" are not read as doses.
    looks_like_medicine = prefix is not None or (matches and matches[0]["score"] >= 88)
    if dose is None and looks_like_medicine and digit and not any(s <= digit.start() < e for s, e in spans):
        bare = re.match(r"\d+(?:\.\d+)?", body[digit.start():])
        if bare:
            dose = bare.group(0)

    return {
        "raw_text": text.strip(),
        "has_prefix": prefix is not None,
        "form": form,
        "name_text": name_text,
        "dose": dose,
        "frequency": frequency,
        "duration": duration,
        "matches": matches,
    }


def _to_item(parsed, line):
    top = parsed["matches"][0] if parsed["matches"] else None
    return {
        "ocr_line_id": line.get("id"),
        "raw_text": parsed["raw_text"],
        "form": parsed["form"],
        "name_text": parsed["name_text"] or None,
        "matched_name": top["name"] if top else None,
        "matched_kind": top["kind"] if top else None,
        "match_score": top["score"] if top else None,
        "match_exact": 1 if top and top["exact"] else 0,
        "drug_ids": [i["id"] for i in top["ingredients"]] if top else [],
        "dose": parsed["dose"],
        "frequency": parsed["frequency"],
        "duration": parsed["duration"],
        "ocr_confidence": line.get("confidence"),
    }


def parse_lines(db, lines):
    """`lines` is a list of dicts with id, text and confidence. Returns a ParseResult."""
    result = ParseResult()
    for line in lines:
        text = (line.get("text") or "").strip()
        if not text:
            continue
        if _HEADER.match(_SERIAL.sub("", text, count=1)):
            result.skipped.append(line)
            continue
        parsed = parse_line(db, text)
        has_details = bool(parsed["dose"] or parsed["frequency"] or parsed["duration"])
        best_score = parsed["matches"][0]["score"] if parsed["matches"] else 0

        # A line with details but no name continues the medicine above it ("1-0-1 x 30 days").
        if not parsed["has_prefix"] and not parsed["name_text"] and has_details and result.items:
            previous = result.items[-1]
            for key in ("dose", "frequency", "duration"):
                if previous[key] is None and parsed[key]:
                    previous[key] = parsed[key]
            previous["raw_text"] += " | " + parsed["raw_text"]
            continue

        if parsed["has_prefix"] or has_details or best_score >= 88:
            result.items.append(_to_item(parsed, line))
        else:
            result.skipped.append(line)
    return result
