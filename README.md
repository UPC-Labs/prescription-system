# DiaRx: prescription analysis for type 2 diabetes

Decision support for doctors and pharmacists. It does not prescribe; the doctor makes the final decision.
This is an academic prototype. Use synthetic data only.

**Stack:** Python, Flask, SQLite, HTML/CSS/JavaScript. Later modules add OpenCV, EasyOCR, scikit-learn and reportlab.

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

Run the tests: `pytest -q` (50 tests).

Other commands: `flask --app run create-user`, `flask --app run seed-drugs` (reload the CSVs),
`flask --app run init-db --reset` (wipe everything).

## What is built

| Module | Status | What it gives you |
|--------|--------|-------------------|
| 1 Foundation | Done | App structure, database, doctor/pharmacist login, CSRF protection, UI |
| 2 Drug knowledge base | Done | 78 drugs, 106 brands (with ingredients, so combinations work), allergy rules, starter interactions, fuzzy name matcher |
| 3 Patients | Done | Patient form with validation, list and search, chart-style detail page, allergies that resolve to drug classes |
| 4 Upload and OCR | Next | |
| 5 and 6 Parsing and verification | Planned | |
| 7 Safety checks | Planned | |
| 8 Recommendations | Planned | |
| 9 and 10 Comparison and report | Planned | |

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
