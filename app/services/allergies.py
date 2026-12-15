"""Turn a typed allergy into the drug classes and generics it should flag."""


def _clean(text):
    return " ".join(text.lower().split())


def resolve(db, allergen):
    """Return the rules behind an allergy. An empty list means it is not recognised."""
    term = _clean(allergen)
    rules = [
        dict(r)
        for r in db.execute(
            """
            SELECT match_type, match_value, level, note FROM allergy_map WHERE term = ?
             ORDER BY CASE level WHEN 'high' THEN 0 ELSE 1 END, match_value
            """,
            (term,),
        )
    ]
    # The allergen may itself be a drug or brand name.
    direct = {}
    for r in db.execute("SELECT generic_name FROM drugs WHERE generic_name = ?", (term,)):
        direct[r["generic_name"]] = "Named drug"
    for r in db.execute(
        """
        SELECT d.generic_name, b.brand_name
          FROM brands b
          JOIN brand_ingredients bi ON bi.brand_id = b.id
          JOIN drugs d ON d.id = bi.drug_id
         WHERE b.brand_name = ?
        """,
        (term,),
    ):
        direct[r["generic_name"]] = f"Ingredient of {r['brand_name']}"
    have = {(r["match_type"], r["match_value"].lower()) for r in rules}
    for generic, note in sorted(direct.items()):
        if ("generic", generic.lower()) not in have:
            rules.append({"match_type": "generic", "match_value": generic, "level": "high", "note": note})
    return rules


def known_terms(db):
    """Words the allergy box can suggest."""
    terms = {r[0] for r in db.execute("SELECT DISTINCT term FROM allergy_map")}
    terms |= {r[0] for r in db.execute("SELECT generic_name FROM drugs")}
    return sorted(terms, key=str.lower)
