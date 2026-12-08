"""Evidence records for tuple elements (Sec. 5.2 of the paper).

Symptom, diagnosis, complication and general treatment elements are looked up in UMLS (definition and
related concepts). Medication elements are additionally looked up in DrugBank (indication, toxicity,
interactions, food interactions, products) and UMLS contraindication relations. Web search (Serper) adds
supplementary results for every element.
"""
from . import drugbank, umls, websearch
from .config import MEDCHECK_MODEL
from .llm import json_call

# UMLS relation labels shown as related concepts on the evidence card, by element category
RELATED_LABELS = {
    "Symptom": ["manifestation_of", "clinically_associated_with", "associated_with", "may_be_caused_by", "is_finding_of_disease"],
    "Diagnosis": ["has_manifestation", "clinically_associated_with", "may_be_treated_by", "may_be_prevented_by",
                  "may_cause", "associated_with", "has_contraindicated_drug", "may_be_diagnosed_by"],
    "Complication": ["clinically_associated_with", "associated_with", "due_to", "cause_of", "may_be_treated_by"],
    "Treatment-Medication": ["may_treat", "may_prevent", "contraindicated_with_disease", "has_mechanism_of_action",
                             "has_physiologic_effect"],
    "Treatment-Examination": ["may_diagnose", "associated_with", "has_method"],
    "Treatment-Other": ["may_treat", "associated_with", "has_method"],
}
WEB_QUERY = {"Symptom": "{x} causes", "Diagnosis": "{x} diagnosis and treatment", "Complication": "{x}",
             "Treatment-Medication": "{x} contraindications", "Treatment-Examination": "{x} indications",
             "Treatment-Other": "{x} indications"}


def _related(rel, limit=8):
    out = {}
    for r in rel:
        out.setdefault(r["label"], [])
        if len(out[r["label"]]) < limit and r["name"]:
            out[r["label"]].append(r["name"])
    return out


def web_contraindications(drug_name, web):
    """Contraindications stated in the web snippets, structured by the LLM (each with its source domain)."""
    snippets = [f"[{r['domain']}] {r['snippet']}" for r in web.get("results", []) if r.get("snippet")]
    if web.get("answer_box") and web["answer_box"].get("text"):
        snippets.insert(0, f"[answer box] {web['answer_box']['text']}")
    if not snippets:
        return []
    prompt = (f"From the search snippets below, list the conditions or situations in which {drug_name} is "
              "contraindicated or should be used with caution. Use only what the snippets state.\n\n"
              + "\n".join(snippets) +
              '\n\nReturn JSON only: {"items": [{"condition": "...", "level": "contraindicated" | "caution", '
              '"source": "<domain>"}]}')
    obj = json_call(MEDCHECK_MODEL, prompt, "web.contraindications")
    return (obj or {}).get("items", [])


def build(element, kind):
    """Evidence record for one element of a given category."""
    rec = {"element": element, "type": kind, "umls": None, "drugbank": None, "contraindications": [], "web": None}
    hit = umls.search(element, kind)
    if hit:
        d = umls.definition(hit["cui"])
        rel = umls.relations(hit["cui"], RELATED_LABELS.get(kind, []))
        rec["umls"] = {"cui": hit["cui"], "name": hit["name"], "definition": d.get("text", ""),
                       "definition_source": d.get("source"), "related": _related(rel)}
    if kind == "Treatment-Medication":
        db = drugbank.find(element)
        if db:
            rec["drugbank"] = drugbank.details(db["drugbank_id"])
            rec["drugbank"]["sample_interactions"] = drugbank.sample_interactions(db["drugbank_id"])
        if rec["umls"]:
            rec["contraindications"] += [{"condition": c, "level": "contraindicated", "source": "UMLS"}
                                         for c in rec["umls"]["related"].get("contraindicated_with_disease", [])]
    web = websearch.search(WEB_QUERY.get(kind, "{x}").format(x=element))
    rec["web"] = web
    if kind == "Treatment-Medication":
        rec["contraindications"] += [dict(c, source=f"Web ({c.get('source', '')})")
                                     for c in web_contraindications(element, web)]
    return rec
