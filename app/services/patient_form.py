"""Validate the patient form. Ranges only catch typing mistakes; they are not clinical thresholds."""

CONDITIONS = (
    ("heart_failure", "Heart failure"),
    ("ascvd", "Atherosclerotic cardiovascular disease"),
    ("ckd", "Chronic kidney disease"),
    ("hypertension", "Hypertension"),
    ("dyslipidemia", "Dyslipidemia"),
)
SEX_CHOICES = (("M", "Male"), ("F", "Female"), ("O", "Other"))

# key, label, type, lowest, highest, required
NUMERIC_FIELDS = (
    ("age", "Age", int, 18, 120, True),
    ("weight_kg", "Weight", float, 20, 400, False),
    ("height_cm", "Height", float, 100, 250, False),
    ("diabetes_duration_years", "Diabetes duration", float, 0, 80, False),
    ("hba1c", "HbA1c", float, 3, 20, False),
    ("egfr", "eGFR", float, 1, 200, False),
    ("bp_systolic", "Systolic pressure", int, 60, 300, False),
    ("bp_diastolic", "Diastolic pressure", int, 30, 200, False),
)


def _number(form, key, label, kind, low, high, required, errors):
    raw = (form.get(key) or "").strip()
    if not raw:
        if required:
            errors[key] = f"{label} is required."
        return None
    try:
        value = kind(raw)
    except ValueError:
        errors[key] = f"{label} must be a {'whole number' if kind is int else 'number'}."
        return None
    if not (low <= value <= high):
        errors[key] = f"{label} must be between {low:g} and {high:g}."
        return None
    return value


def parse(form):
    """Return (data, errors). data holds every patient column; errors maps field name to message."""
    errors, data = {}, {}

    name = " ".join((form.get("name") or "").split())
    if not name:
        errors["name"] = "Enter the patient's name or an alias."
    elif len(name) > 120:
        errors["name"] = "Name must be 120 characters or fewer."
    data["name"] = name

    sex = form.get("sex", "")
    if sex not in dict(SEX_CHOICES):
        errors["sex"] = "Choose a sex."
    data["sex"] = sex

    for key, label, kind, low, high, required in NUMERIC_FIELDS:
        data[key] = _number(form, key, label, kind, low, high, required, errors)

    systolic, diastolic = data["bp_systolic"], data["bp_diastolic"]
    if (systolic is None) != (diastolic is None):
        missing = "bp_diastolic" if diastolic is None else "bp_systolic"
        errors.setdefault(missing, "Enter both blood pressure values, or leave both empty.")
    elif systolic is not None and systolic <= diastolic:
        errors.setdefault("bp_systolic", "Systolic pressure must be higher than diastolic.")

    for key, _label in CONDITIONS:
        data[key] = 1 if form.get(key) else 0

    notes = (form.get("notes") or "").strip()
    if len(notes) > 1000:
        errors["notes"] = "Notes must be 1000 characters or fewer."
    data["notes"] = notes or None
    return data, errors


def values_from_row(row):
    """Form values for a stored patient (numbers as plain text, no trailing .0)."""
    values = {}
    for key in row.keys():
        value = row[key]
        values[key] = "" if value is None else (f"{value:g}" if isinstance(value, float) else value)
    return values


def bmi(weight_kg, height_cm):
    if not weight_kg or not height_cm:
        return None
    return round(weight_kg / (height_cm / 100) ** 2, 1)


def condition_labels(row):
    return [label for key, label in CONDITIONS if row[key]]
