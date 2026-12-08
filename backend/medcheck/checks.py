"""Reasoning tuple verification (Sec. 5.3 of the paper).

Within-tuple checking: each pair of adjacent elements is confirmed when a curated source (UMLS relation,
or DrugBank indication text for a medication) records a relationship between them; otherwise it is
unconfirmed. Web results are supplementary and never confirm a relationship.

Cross-tuple conflict checking: medications are compared with the patient's conditions (UMLS
contraindication relations and contraindications stated in web results), with each other (DrugBank
drug-drug interactions), and with foods or substances the patient reports (DrugBank food interactions).
"""
from itertools import combinations

from . import drugbank, umls
from .config import CONFLICT_MODEL
from .llm import json_call
from .text import norm, same_concept, strict_concept

PAIR_LABELS = {
    ("Symptom", "Diagnosis"): (["manifestation_of", "clinically_associated_with", "associated_with",
                                "is_finding_of_disease", "may_be_caused_by"],
                               ["has_manifestation", "clinically_associated_with", "associated_with",
                                "has_finding", "disease_has_finding", "may_cause", "cause_of"]),
    ("Diagnosis", "Complication"): (["may_cause", "cause_of", "has_manifestation", "associated_with",
                                     "clinically_associated_with"],
                                    ["due_to", "associated_with", "clinically_associated_with", "manifestation_of",
                                     "may_be_caused_by"]),
    ("Diagnosis", "Treatment-Medication"): (["may_be_treated_by", "may_be_prevented_by"], ["may_treat", "may_prevent"]),
    ("Diagnosis", "Treatment-Examination"): (["may_be_diagnosed_by", "has_evaluation", "associated_with"],
                                             ["may_diagnose", "associated_with"]),
    ("Diagnosis", "Treatment-Other"): (["may_be_treated_by", "associated_with"], ["may_treat", "associated_with"]),
}
SUBSTANCES = ["alcohol", "grapefruit", "caffeine", "st. john", "tyramine", "dairy", "calcium", "iron",
              "vitamin k", "potassium", "tobacco", "smok"]


def _names(element, kind):
    cands = umls.candidates(element, kind)
    return (cands[0] if cands else None), [element] + [c["name"] for c in cands]


def check_pair(a, ka, b, kb):
    """Confirm the relation between adjacent elements a (kind ka) and b (kind kb)."""
    labels = PAIR_LABELS.get((ka, kb))
    if not labels:
        return {"status": "unconfirmed", "evidence_source": None, "relation": None}
    _, names_a = _names(a, ka)
    _, names_b = _names(b, kb)
    for elem, kind, other_names, lab in ((a, ka, names_b, labels[0]), (b, kb, names_a, labels[1])):
        for hit in umls.candidates(elem, kind):
            for r in umls.relations(hit["cui"], lab):
                if any(strict_concept(r["name"], n) for n in other_names):
                    return {"status": "confirmed", "evidence_source": "UMLS", "relation": r["label"],
                            "matched": f"{hit['name']} {r['label']} {r['name']}"}
    if kb == "Treatment-Medication":
        db = drugbank.find(b)
        if db and any(drugbank.text_mentions(db["drugbank_id"], n) for n in names_a):
            return {"status": "confirmed", "evidence_source": "DrugBank", "relation": "indication"}
    return {"status": "unconfirmed", "evidence_source": None, "relation": None}


def conflicts(nodes, evidence, case_text):
    """Potential conflicts across the current reasoning structure.

    nodes: [{id, type, label}] (current nodes); evidence: node id -> evidence record."""
    meds = [n for n in nodes if n["type"] == "Treatment-Medication"]
    conds = [n for n in nodes if n["type"] in ("Symptom", "Diagnosis", "Complication")]
    out = []
    # 1) drug - condition: curated (UMLS) contraindications in both directions
    for m in meds:
        _, med_names = _names(m["label"], "Treatment-Medication")
        db = (evidence.get(m["id"]) or {}).get("drugbank")
        if db:
            med_names.append(db["name"])
        for c in conds:
            hc, cond_names = _names(c["label"], c["type"])
            hit = None
            if hc:
                for r in umls.relations(hc["cui"], ["has_contraindicated_drug"]):
                    if any(same_concept(r["name"], n) for n in med_names):
                        hit = f"UMLS lists {r['name']} as contraindicated in {hc['name']}."
                        break
            if not hit:
                for ci in (evidence.get(m["id"]) or {}).get("contraindications", []):
                    if ci.get("source") == "UMLS" and any(same_concept(ci["condition"], n) for n in cond_names):
                        hit = f"UMLS lists {ci['condition']} as a contraindication of {m['label']}."
                        break
            if hit:
                out.append({"kind": "drug-condition", "source": "UMLS", "level": "contraindicated",
                            "nodes": [m["id"], c["id"]], "description": hit})
    # 2) drug - condition: contraindications stated in web results, matched to the patient's conditions
    if meds and conds:
        for m in meds:
            items = [ci for ci in (evidence.get(m["id"]) or {}).get("contraindications", [])
                     if ci.get("source", "").startswith("Web")]
            if not items:
                continue
            prompt = ("A treatment is being considered for a patient.\n"
                      f"Treatment: {m['label']}\n"
                      "Patient conditions and findings: " + "; ".join(f"[{c['id']}] {c['label']}" for c in conds) + "\n"
                      "Contraindications and cautions of the treatment from web sources:\n"
                      + "\n".join(f"- {ci['condition']} ({ci.get('level')}, {ci.get('source')})" for ci in items) +
                      "\n\nWhich patient conditions fall under one of the listed contraindications or cautions? Rules:\n"
                      "- A match requires the patient condition to be the same condition as the listed one or a specific "
                      "instance of it (e.g. 'asthma exacerbation' falls under 'asthma').\n"
                      "- Hypersensitivity or allergy items match only a documented allergy to this treatment.\n"
                      "- Population items (elderly, children, pregnancy, breastfeeding) match only if the conditions state "
                      "that the patient belongs to that population.\n"
                      "- Do not use outside knowledge; when in doubt, do not match.\n"
                      'Return JSON only: {"matches": [{"condition_id": "...", "contraindication": "...", '
                      '"level": "contraindicated" | "caution", "source": "..."}]}')
            res = json_call(CONFLICT_MODEL, prompt, "conflict.web_match.v2") or {}
            valid = {c["id"]: c for c in conds}
            for x in res.get("matches", []):
                c = valid.get(str(x.get("condition_id")))
                if c and not any(o["nodes"] == [m["id"], c["id"]] for o in out):
                    out.append({"kind": "drug-condition", "source": x.get("source") or "Web",
                                "level": x.get("level", "caution"), "nodes": [m["id"], c["id"]],
                                "description": f"Web sources list \"{x.get('contraindication')}\" as a "
                                               f"{x.get('level', 'caution')} for {m['label']}."})
    # 3) drug - drug (DrugBank)
    for a, b in combinations(meds, 2):
        da, dbb = drugbank.find(a["label"]), drugbank.find(b["label"])
        if da and dbb:
            desc = drugbank.interaction(da["drugbank_id"], dbb["drugbank_id"])
            if desc:
                out.append({"kind": "drug-drug", "source": "DrugBank", "level": "interaction",
                            "nodes": [a["id"], b["id"]], "description": desc})
    # 4) drug - food or substance reported by the patient (DrugBank food interactions)
    text = norm(case_text)
    for m in meds:
        db = (evidence.get(m["id"]) or {}).get("drugbank") or {}
        for f in db.get("food_interactions", []):
            for s in SUBSTANCES:
                if s in f.lower() and s in text:
                    out.append({"kind": "drug-food", "source": "DrugBank", "level": "interaction",
                                "nodes": [m["id"]], "description": f"{f} (the patient reports {s})."})
                    break
    return out
