-- DiaRx schema (SQLite). Safe to run repeatedly: every table uses IF NOT EXISTS.

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    full_name     TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('doctor', 'pharmacist')),
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

-- ---------------------------------------------------------------- drug knowledge base (Module 2)

CREATE TABLE IF NOT EXISTS drugs (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    generic_name      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    drug_class        TEXT NOT NULL,   -- used for duplicate-therapy checks
    category          TEXT NOT NULL,
    max_daily_dose_mg REAL,            -- stays empty until sourced from a monograph (Module 7)
    notes             TEXT
);

CREATE TABLE IF NOT EXISTS brands (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    brand_name TEXT NOT NULL UNIQUE COLLATE NOCASE
);

-- A brand can contain several active ingredients (fixed-dose combinations).
CREATE TABLE IF NOT EXISTS brand_ingredients (
    brand_id INTEGER NOT NULL REFERENCES brands (id) ON DELETE CASCADE,
    drug_id  INTEGER NOT NULL REFERENCES drugs (id) ON DELETE CASCADE,
    PRIMARY KEY (brand_id, drug_id)
);
CREATE INDEX IF NOT EXISTS idx_brand_ingredients_drug ON brand_ingredients (drug_id);

-- What a typed allergy term means: which drug classes or generics it should flag.
CREATE TABLE IF NOT EXISTS allergy_map (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    term        TEXT NOT NULL COLLATE NOCASE,
    match_type  TEXT NOT NULL CHECK (match_type IN ('class', 'generic')),
    match_value TEXT NOT NULL COLLATE NOCASE,
    level       TEXT NOT NULL CHECK (level IN ('high', 'advisory')),
    note        TEXT
);
CREATE INDEX IF NOT EXISTS idx_allergy_map_term ON allergy_map (term);

-- One row per unordered pair; drug_a_id is always the smaller id.
CREATE TABLE IF NOT EXISTS interactions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    drug_a_id   INTEGER NOT NULL REFERENCES drugs (id) ON DELETE CASCADE,
    drug_b_id   INTEGER NOT NULL REFERENCES drugs (id) ON DELETE CASCADE,
    severity    TEXT NOT NULL CHECK (severity IN ('major', 'moderate', 'minor', 'unknown')),
    description TEXT NOT NULL,
    source      TEXT NOT NULL,
    CHECK (drug_a_id < drug_b_id),
    UNIQUE (drug_a_id, drug_b_id)
);
CREATE INDEX IF NOT EXISTS idx_interactions_b ON interactions (drug_b_id);

-- ---------------------------------------------------------------- patients (Module 3)

CREATE TABLE IF NOT EXISTS patients (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    code                    TEXT NOT NULL UNIQUE,
    name                    TEXT NOT NULL,
    age                     INTEGER NOT NULL CHECK (age BETWEEN 18 AND 120),
    sex                     TEXT NOT NULL CHECK (sex IN ('M', 'F', 'O')),
    weight_kg               REAL,
    height_cm               REAL,
    diabetes_duration_years REAL,
    hba1c                   REAL,          -- percent
    egfr                    REAL,          -- mL/min/1.73 m2
    bp_systolic             INTEGER,
    bp_diastolic            INTEGER,
    heart_failure           INTEGER NOT NULL DEFAULT 0,
    ascvd                   INTEGER NOT NULL DEFAULT 0,
    ckd                     INTEGER NOT NULL DEFAULT 0,
    hypertension            INTEGER NOT NULL DEFAULT 0,
    dyslipidemia            INTEGER NOT NULL DEFAULT 0,
    notes                   TEXT,
    created_by              INTEGER REFERENCES users (id),
    created_at              TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at              TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_patients_name ON patients (name);

CREATE TABLE IF NOT EXISTS patient_allergies (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL REFERENCES patients (id) ON DELETE CASCADE,
    allergen   TEXT NOT NULL COLLATE NOCASE,
    reaction   TEXT,
    UNIQUE (patient_id, allergen)
);

-- ---------------------------------------------------------------- prescriptions (Modules 4 and 5)
-- Existing databases pick these tables up with: flask --app run init-db

CREATE TABLE IF NOT EXISTS prescriptions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id    INTEGER NOT NULL REFERENCES patients (id) ON DELETE CASCADE,
    file_token    TEXT NOT NULL UNIQUE,   -- page images are stored as <token>-<page>.png
    original_name TEXT NOT NULL,
    page_count    INTEGER NOT NULL DEFAULT 1,
    status        TEXT NOT NULL DEFAULT 'uploaded'
                  CHECK (status IN ('uploaded', 'read', 'failed', 'verified')),
    ocr_engine    TEXT,
    ocr_seconds   REAL,
    error         TEXT,
    uploaded_by   INTEGER REFERENCES users (id),
    uploaded_at   TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_prescriptions_patient ON prescriptions (patient_id);

-- Every line the OCR engine read, kept so a person can compare it with the image.
CREATE TABLE IF NOT EXISTS ocr_lines (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    prescription_id INTEGER NOT NULL REFERENCES prescriptions (id) ON DELETE CASCADE,
    page            INTEGER NOT NULL DEFAULT 1,
    line_no         INTEGER NOT NULL,
    text            TEXT NOT NULL,
    confidence      REAL            -- 0 to 100
);
CREATE INDEX IF NOT EXISTS idx_ocr_lines_rx ON ocr_lines (prescription_id);

-- One row per medicine found on the prescription.
CREATE TABLE IF NOT EXISTS prescription_items (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    prescription_id INTEGER NOT NULL REFERENCES prescriptions (id) ON DELETE CASCADE,
    ocr_line_id     INTEGER REFERENCES ocr_lines (id) ON DELETE SET NULL,
    raw_text        TEXT NOT NULL,
    form            TEXT,           -- Tablet, Capsule, Injection ...
    name_text       TEXT,           -- the medicine name as read
    matched_name    TEXT,           -- the brand or generic it was matched to
    matched_kind    TEXT,           -- brand or generic
    match_score     INTEGER,
    match_exact     INTEGER NOT NULL DEFAULT 0,
    dose            TEXT,
    frequency       TEXT,
    duration        TEXT,
    ocr_confidence  REAL,
    verified        INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_items_rx ON prescription_items (prescription_id);

-- The active ingredients behind each item (a combination brand has several).
CREATE TABLE IF NOT EXISTS prescription_item_drugs (
    item_id INTEGER NOT NULL REFERENCES prescription_items (id) ON DELETE CASCADE,
    drug_id INTEGER NOT NULL REFERENCES drugs (id),
    PRIMARY KEY (item_id, drug_id)
);
