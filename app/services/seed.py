"""Load the drug knowledge base from data/*.csv.

Safe to run again: drugs and brands are updated in place (ids stay stable so
later modules can reference them); allergy rules and demo interactions are
replaced. Any bad reference stops the load with the file name and line number.
"""
import csv
import fnmatch
from itertools import product
from pathlib import Path

DEMO_SOURCE = "Demo seed - verify against DDInter before clinical use"


def _rows(path):
    with open(path, newline="", encoding="utf-8-sig") as handle:
        for line_no, row in enumerate(csv.DictReader(handle), start=2):
            cleaned = {k.strip(): (v or "").strip() for k, v in row.items() if k}
            if any(cleaned.values()):
                yield line_no, cleaned


def _fail(path, line_no, message):
    raise ValueError(f"{Path(path).name} line {line_no}: {message}")


def _seed_drugs(db, path):
    count = 0
    for line_no, r in _rows(path):
        if not r["generic_name"] or not r["drug_class"] or not r["category"]:
            _fail(path, line_no, "generic_name, drug_class and category are required")
        db.execute(
            """
            INSERT INTO drugs (generic_name, drug_class, category, notes) VALUES (?, ?, ?, ?)
            ON CONFLICT (generic_name) DO UPDATE SET
                drug_class = excluded.drug_class,
                category = excluded.category,
                notes = excluded.notes
            """,
            (r["generic_name"], r["drug_class"], r["category"], r.get("notes") or None),
        )
        count += 1
    return count


def _seed_brands(db, path, drug_ids):
    count = 0
    for line_no, r in _rows(path):
        name = r["brand_name"]
        ingredients = [part.strip().lower() for part in r["ingredients"].split("+") if part.strip()]
        if not name or not ingredients:
            _fail(path, line_no, "brand_name and ingredients are required")
        unknown = [i for i in ingredients if i not in drug_ids]
        if unknown:
            _fail(path, line_no, f"unknown ingredient '{unknown[0]}' (add it to drugs.csv first)")
        db.execute("INSERT OR IGNORE INTO brands (brand_name) VALUES (?)", (name,))
        brand_id = db.execute("SELECT id FROM brands WHERE brand_name = ?", (name,)).fetchone()[0]
        db.execute("DELETE FROM brand_ingredients WHERE brand_id = ?", (brand_id,))
        for ingredient in dict.fromkeys(ingredients):
            db.execute(
                "INSERT INTO brand_ingredients (brand_id, drug_id) VALUES (?, ?)",
                (brand_id, drug_ids[ingredient]),
            )
        count += 1
    return count


def _seed_allergy_map(db, path, drug_ids, classes):
    db.execute("DELETE FROM allergy_map")
    count = 0
    for line_no, r in _rows(path):
        kind, value, level = r["match_type"], r["match_value"], r["level"]
        if kind == "class" and value.lower() not in classes:
            _fail(path, line_no, f"unknown drug class '{value}'")
        if kind == "generic" and value.lower() not in drug_ids:
            _fail(path, line_no, f"unknown generic '{value}'")
        if kind not in ("class", "generic") or level not in ("high", "advisory"):
            _fail(path, line_no, "match_type must be class or generic; level must be high or advisory")
        for term in (t.strip() for t in r["term"].split("|")):
            if term:
                db.execute(
                    "INSERT INTO allergy_map (term, match_type, match_value, level, note) VALUES (?, ?, ?, ?, ?)",
                    (term, kind, value, level, r.get("note") or None),
                )
                count += 1
    return count


def _expand(spec, drug_ids, by_class, path, line_no):
    """A spec is a generic name, or class:Name (a * wildcard is allowed in the class name)."""
    if spec.lower().startswith("class:"):
        pattern = spec[6:].strip().lower()
        ids = [d for cls, members in by_class.items() if fnmatch.fnmatchcase(cls, pattern) for d in members]
        if not ids:
            _fail(path, line_no, f"no drug class matches '{spec}'")
        return ids
    if spec.lower() not in drug_ids:
        _fail(path, line_no, f"unknown drug '{spec}'")
    return [drug_ids[spec.lower()]]


def _seed_interactions(db, path, drug_ids, by_class):
    db.execute("DELETE FROM interactions WHERE source = ?", (DEMO_SOURCE,))
    pairs = 0
    for line_no, r in _rows(path):
        severity = r["severity"].lower()
        if severity not in ("major", "moderate", "minor", "unknown") or not r["description"]:
            _fail(path, line_no, "severity must be major, moderate, minor or unknown, with a description")
        left = _expand(r["drug_a"], drug_ids, by_class, path, line_no)
        right = _expand(r["drug_b"], drug_ids, by_class, path, line_no)
        for a, b in product(left, right):
            if a == b:
                continue
            low, high = sorted((a, b))
            cursor = db.execute(
                """
                INSERT OR IGNORE INTO interactions (drug_a_id, drug_b_id, severity, description, source)
                VALUES (?, ?, ?, ?, ?)
                """,
                (low, high, severity, r["description"], r.get("source") or DEMO_SOURCE),
            )
            pairs += cursor.rowcount
    return pairs


def seed_knowledge_base(db, data_dir):
    """Load everything. Returns counts. The caller commits."""
    data_dir = Path(data_dir)
    counts = {}
    counts["drugs"] = _seed_drugs(db, data_dir / "drugs.csv")

    drug_ids, by_class = {}, {}
    for row in db.execute("SELECT id, generic_name, drug_class FROM drugs"):
        drug_ids[row["generic_name"].lower()] = row["id"]
        by_class.setdefault(row["drug_class"].lower(), []).append(row["id"])

    counts["brands"] = _seed_brands(db, data_dir / "brands.csv", drug_ids)
    counts["allergy rules"] = _seed_allergy_map(db, data_dir / "allergy_map.csv", drug_ids, set(by_class))
    counts["interaction pairs"] = _seed_interactions(db, data_dir / "interactions.csv", drug_ids, by_class)
    return counts
