from flask import Blueprint, abort, jsonify, render_template, request

from .auth import login_required
from .db import get_db
from .services.drug_lookup import lookup

bp = Blueprint("drugs", __name__, url_prefix="/drugs")

SEVERITY_ORDER = "CASE i.severity WHEN 'major' THEN 0 WHEN 'moderate' THEN 1 WHEN 'minor' THEN 2 ELSE 3 END"


def _like(text):
    escaped = text.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
    return f"%{escaped}%"


@bp.get("/")
@login_required
def index():
    conn = get_db()
    q = request.args.get("q", "").strip()[:80]
    category = request.args.get("category", "").strip()
    rows = conn.execute(
        """
        SELECT d.id, d.generic_name, d.drug_class, d.category,
               (SELECT COUNT(*) FROM brand_ingredients bi WHERE bi.drug_id = d.id) AS brand_count,
               (SELECT COUNT(*) FROM interactions i
                 WHERE i.drug_a_id = d.id OR i.drug_b_id = d.id) AS interaction_count
          FROM drugs d
         WHERE (:q = ''
                OR d.generic_name LIKE :like ESCAPE '\\'
                OR d.drug_class LIKE :like ESCAPE '\\'
                OR EXISTS (SELECT 1 FROM brand_ingredients bi
                             JOIN brands b ON b.id = bi.brand_id
                            WHERE bi.drug_id = d.id AND b.brand_name LIKE :like ESCAPE '\\'))
           AND (:category = '' OR d.category = :category)
         ORDER BY d.category, d.generic_name
        """,
        {"q": q, "like": _like(q), "category": category},
    ).fetchall()
    categories = [r[0] for r in conn.execute("SELECT DISTINCT category FROM drugs ORDER BY category")]
    return render_template("drugs/list.html", drugs=rows, categories=categories, q=q, category=category)


@bp.get("/<int:drug_id>")
@login_required
def detail(drug_id):
    conn = get_db()
    drug = conn.execute("SELECT * FROM drugs WHERE id = ?", (drug_id,)).fetchone()
    if drug is None:
        abort(404)
    brands = conn.execute(
        """
        SELECT b.brand_name,
               (SELECT GROUP_CONCAT(d2.generic_name, ' + ')
                  FROM brand_ingredients bi2 JOIN drugs d2 ON d2.id = bi2.drug_id
                 WHERE bi2.brand_id = b.id) AS ingredients,
               (SELECT COUNT(*) FROM brand_ingredients bi3 WHERE bi3.brand_id = b.id) AS ingredient_count
          FROM brands b JOIN brand_ingredients bi ON bi.brand_id = b.id
         WHERE bi.drug_id = ?
         ORDER BY b.brand_name
        """,
        (drug_id,),
    ).fetchall()
    interactions = conn.execute(
        f"""
        SELECT i.severity, i.description, i.source,
               CASE WHEN i.drug_a_id = :id THEN b.id ELSE a.id END AS other_id,
               CASE WHEN i.drug_a_id = :id THEN b.generic_name ELSE a.generic_name END AS other_name
          FROM interactions i
          JOIN drugs a ON a.id = i.drug_a_id
          JOIN drugs b ON b.id = i.drug_b_id
         WHERE i.drug_a_id = :id OR i.drug_b_id = :id
         ORDER BY {SEVERITY_ORDER}, other_name
        """,
        {"id": drug_id},
    ).fetchall()
    allergy_rules = conn.execute(
        """
        SELECT term, match_type, level, note FROM allergy_map
         WHERE (match_type = 'class' AND match_value = ?)
            OR (match_type = 'generic' AND match_value = ?)
         ORDER BY level, term
        """,
        (drug["drug_class"], drug["generic_name"]),
    ).fetchall()
    return render_template(
        "drugs/detail.html", drug=drug, brands=brands, interactions=interactions, allergy_rules=allergy_rules
    )


@bp.get("/api/match")
@login_required
def match():
    """Match text as written on a prescription to brands and generics."""
    text = request.args.get("q", "")[:80]
    return jsonify(lookup(get_db(), text))
