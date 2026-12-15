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
