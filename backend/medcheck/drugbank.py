"""Local DrugBank 5.1.11 (SQLite) lookups."""
import re
import sqlite3
import threading

from .config import DRUGBANK_DB
from .text import concept_query, norm

_local = threading.local()


def _db():
    if not hasattr(_local, "conn"):
        _local.conn = sqlite3.connect(f"file:{DRUGBANK_DB}?mode=ro", uri=True, check_same_thread=False)
    return _local.conn


def find(name):
    """Map a medication element to a DrugBank entry {drugbank_id, name}, or None (e.g. for drug classes)."""
    q = concept_query(name, "Treatment-Medication")
    cands = [q] + [p.strip() for p in re.split(r",| and | plus | or |/", q) if p.strip() and p.strip() != q]
    for c in cands:
        for sql in ("SELECT drugbank_id, name FROM Drugs WHERE name = ? COLLATE NOCASE",
                    "SELECT d.drugbank_id, d.name FROM Synonyms s JOIN Drugs d USING (drugbank_id) "
                    "WHERE s.synonym_name = ? COLLATE NOCASE"):
            row = _db().execute(sql, (c,)).fetchone()
            if row:
                return {"drugbank_id": row[0], "name": row[1], "matched": c}
    return None


def details(drugbank_id):
    db = _db()
    d = db.execute("SELECT name, description, indication, toxicity FROM Drugs WHERE drugbank_id=?", (drugbank_id,)).fetchone()
    if not d:
        return None
    foods = [r[0] for r in db.execute("SELECT interaction FROM FoodInteraction WHERE drugbank_id=?", (drugbank_id,))]
    products = [r[0] for r in db.execute(
        "SELECT DISTINCT name FROM Products WHERE drugbank_id=? AND name IS NOT NULL LIMIT 8", (drugbank_id,))]
    n_inter = db.execute("SELECT COUNT(*) FROM DrugInteraction WHERE drugbank_id=?", (drugbank_id,)).fetchone()[0]
    clean = lambda t: re.sub(r"\[[A-Z]?\d+(?:, ?[A-Z]?\d+)*\]", "", t or "").strip()
    return {"drugbank_id": drugbank_id, "name": d[0], "description": clean(d[1]), "indication": clean(d[2]),
            "toxicity": clean(d[3]), "food_interactions": foods, "products": products,
            "n_drug_interactions": n_inter}


def interaction(id_a, id_b):
    """Documented interaction between two DrugBank drugs, or None."""
    row = _db().execute("SELECT drugInteraction_description FROM DrugInteraction WHERE drugbank_id=? AND drugbank_id_anti=?",
                        (id_a, id_b)).fetchone()
    return row[0] if row else None


def sample_interactions(drugbank_id, limit=6):
    return [{"drug": r[0], "description": r[1]} for r in _db().execute(
        "SELECT name_anti, drugInteraction_description FROM DrugInteraction WHERE drugbank_id=? LIMIT ?",
        (drugbank_id, limit))]


def text_mentions(drugbank_id, term):
    """Whether the drug's indication text mentions the term (used as supporting evidence for a treatment link)."""
    d = details(drugbank_id)
    t = norm(term)
    return bool(d and t and len(t) > 3 and t in norm(d.get("indication", "")))
