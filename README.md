# DiaRx: prescription analysis for type 2 diabetes

Decision support for doctors and pharmacists. It does not prescribe; the doctor makes the final decision.
This is an academic prototype. Use synthetic data only.

**Stack:** Python, Flask, SQLite, HTML/CSS/JavaScript. OCR uses OpenCV with EasyOCR or Tesseract. Later modules add scikit-learn and reportlab.

## Run it

Windows (PowerShell). On macOS or Linux use `source venv/bin/activate` instead of the activate line.

```powershell
cd prescription-system
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt

flask --app run setup      # first time only: tables, drug data, demo accounts, demo patients
python run.py              # open http://127.0.0.1:5000
```

Demo logins (created by `setup`; change or remove them before any real use):

| Role       | Username   | Password       | Can do                                  |
|------------|------------|----------------|-----------------------------------------|
| Doctor     | doctor     | doctor123      | Add and edit patients, manage allergies |
| Pharmacist | pharmacist | pharmacist123  | View patients and the drug library      |

Set your own secret before sharing the app with anyone: `set SECRET_KEY=something-long-and-random`.

Run the tests: `pytest -q` (98 tests).

Other commands: `flask --app run create-user`, `flask --app run seed-drugs` (reload the CSVs),
`flask --app run init-db --reset` (wipe everything).

## What is built

| Module | Status | What it gives you |
|--------|--------|-------------------|
| 1 Foundation | Done | App structure, database, doctor/pharmacist login, CSRF protection, UI |
| 2 Drug knowledge base | Done | 78 drugs, 106 brands (with ingredients, so combinations work), allergy rules, starter interactions, fuzzy name matcher |
| 3 Patients | Done | Patient form with validation, list and search, chart-style detail page, allergies that resolve to drug classes |
| 4 Upload and OCR | Done | Upload JPG, PNG or PDF, straighten and clean the image, read it with EasyOCR or Tesseract |
| 5 Parsing | Done | Turns each line into form, medicine, dose, frequency, duration; matches names to the drug library; flags weak matches |
| 6 Verification | Next | Pharmacist corrects and confirms each line |
| 7 Safety checks | Planned | |
| 8 Recommendations | Planned | |
| 9 and 10 Comparison and report | Planned | |

## Reading prescriptions (Modules 4 and 5)

Existing database? Add the new tables with `flask --app run init-db` (your data is kept).

Install the OCR pieces: `pip install -r requirements.txt`, then **one** engine:

- **Tesseract (small, quick to set up).** Windows: install from the UB Mannheim build, then either add it
  to PATH or set `TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe`.
- **EasyOCR (heavier, usually better on photos).** `pip install easyocr`. This pulls in PyTorch (about 200 MB
  or more); the first run also downloads its models. CPU is fine.

`OCR_ENGINE` can be `auto` (default: EasyOCR if installed, else Tesseract), `easyocr` or `tesseract`.

`flask --app run make-samples` draws two synthetic prescriptions into `samples/` so you can try the upload.
Only the page images are stored (in `instance/uploads`); the uploaded original is not kept.

**Tested vs not tested:** Tesseract is tested here on both samples (clean and tilted/noisy). The EasyOCR
path is written but could not be run in the build environment (the PyTorch download was blocked), so
check it on your laptop and tell me if it misbehaves.

## Folder map

```
app/
  __init__.py        app factory
  db.py, schema.sql  database and the setup commands
  auth.py            login, roles
  security.py        CSRF, response headers
  main.py            dashboard
  patients.py        patient pages
  drugs.py           drug library and the matcher endpoint
  services/          logic with no web code: seed, drug_lookup, allergies, patient_form ...
  templates/, static/
data/                drugs.csv, brands.csv, allergy_map.csv, interactions.csv
tests/
```

## Things to know

- **The drug data is a starter set.** Brand-to-ingredient mappings and the 171 interaction pairs were hand-written
  for development. Check them against a reliable source before you rely on them, and replace the interactions
  with the full DDInter data in Module 7. The interaction rows are labelled as demo data in the app.
- **No dose limits yet.** `max_daily_dose_mg` is empty on purpose; fill it from product monographs in Module 7.
- **Name matching never auto-accepts a guess.** Look-alike names (glipizide, glimepiride, gliclazide) are a real
  safety risk, so only an exact match is called exact. Everything else is a suggestion a person must confirm.
- **Fonts** (Atkinson Hyperlegible and Source Serif) load from Google Fonts when you are online. Offline, the app
  falls back to system fonts and still works.
- **Changing the schema later:** there is no migration tool yet. During development, `init-db --reset` then `setup`.
