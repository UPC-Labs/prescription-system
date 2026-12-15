"""Match text as written on a prescription to brands and generic names.

Look-alike drug names are a real safety risk (glipizide, glimepiride, gliclazide).
So only an exact match is reported as "exact"; everything else is a suggestion
that a person must confirm. Module 6 builds the confirmation screen on this.
"""
import re

from rapidfuzz import fuzz, process

FORM_WORDS = {
    "tab", "tabs", "tablet", "tablets", "cap", "caps", "capsule", "capsules",
    "inj", "injection", "syp", "syrup", "susp", "drops", "oint", "ointment", "sr", "xr", "er",
}
_STRENGTH = re.compile(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|ug|g|ml|iu|units?|%)\b", re.IGNORECASE)


def normalize(text):
    """Lower-case, drop strengths, dosage-form words and bare numbers, treat hyphens as spaces."""
    text = _STRENGTH.sub(" ", text.lower())
    text = re.sub(r"[^a-z0-9 ]", " ", text.replace("-", " "))
    words = [w for w in text.split() if w not in FORM_WORDS and not w.isdigit()]
    return " ".join(words)


def _catalog(db):
    drugs = {
        row["id"]: {"id": row["id"], "generic_name": row["generic_name"], "drug_class": row["drug_class"]}
        for row in db.execute("SELECT id, generic_name, drug_class FROM drugs")
    }
    entries = []
    for row in db.execute(
        """
        SELECT b.brand_name, GROUP_CONCAT(bi.drug_id) AS ids
          FROM brands b JOIN brand_ingredients bi ON bi.brand_id = b.id
         GROUP BY b.id
        """
    ):
        ids = [int(i) for i in row["ids"].split(",")]
        entries.append((normalize(row["brand_name"]), row["brand_name"], "brand", ids))
    for drug_id, drug in drugs.items():
        entries.append((normalize(drug["generic_name"]), drug["generic_name"], "generic", [drug_id]))
    return entries, drugs


def _result(entry, drugs, score, exact):
    _key, name, kind, ids = entry
    if exact:
        confidence = "exact"
    elif score >= 90:
        confidence = "close"
    else:
        confidence = "check"
    return {
        "name": name,
        "kind": kind,
        "score": int(round(score)),
        "exact": exact,
        "confidence": confidence,
        "ingredients": sorted((drugs[i] for i in ids), key=lambda d: d["generic_name"]),
    }


def lookup(db, text, limit=5, cutoff=75):
    query = normalize(text)
    if not query:
        return []
    entries, drugs = _catalog(db)
    exact = [e for e in entries if e[0] == query]
    if exact:
        return [_result(e, drugs, 100, True) for e in exact][:limit]
    keys = [e[0] for e in entries]
    found = process.extract(query, keys, scorer=fuzz.WRatio, score_cutoff=cutoff, limit=limit * 2)
    results, seen = [], set()
    for _key, score, index in found:
        entry = entries[index]
        marker = (entry[1].lower(), entry[2])
        if marker in seen:
            continue
        seen.add(marker)
        results.append(_result(entry, drugs, score, False))
    return results[:limit]
