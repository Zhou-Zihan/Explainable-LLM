# ARCHIVED: reference-annotation design, superseded by verification-based evaluation. Run from the parent folder with PYTHONPATH=.
"""Step 3: blind reference annotation by two strong LLMs from different vendors.

Each annotator sees the case and MedCheck's response *text* (plain_text, i.e. the
JSON tuples removed) and writes the reasoning tuples the text asserts, following
the nine templates. They never see the system's tuples.

Usage: python annotate.py [--run 0]
Output: outputs/annotations.jsonl (one record per case x annotator)
"""
import argparse
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import TEMPLATES, append_jsonl, chat_json, get_client, read_jsonl

OUT = Path(__file__).parent / "outputs"
ANNOTATORS = {"A": "anthropic/claude-opus-5.5", "B": "openai/gpt-5.5"}

TEMPLATE_LINES = "\n".join(f"{k}: ({', '.join(v)})" for k, v in TEMPLATES.items())

GUIDELINE = f"""You are an expert clinical annotator. You will read a simulated clinical case and an AI assistant's
response to it. Your task is to write down, as reasoning tuples, the clinical reasoning that the RESPONSE asserts.

Reasoning-tuple templates (use only these nine key combinations):
{TEMPLATE_LINES}

Entity categories:
- Symptom: symptoms, physical signs, history items, laboratory or imaging findings that the response uses as evidence.
- Diagnosis: a disease or condition the response proposes as the explanation (including the main/working diagnosis).
- Complication: a condition the response presents as arising from a diagnosis.
- Treatment-Medication: a drug or drug class the response recommends.
- Treatment-Examination: a diagnostic test or examination the response recommends.
- Treatment-Other: other management the response recommends (procedure, surgery, referral, counselling, lifestyle, monitoring).

Rules:
1. Annotate only what the response states or directly implies. Do not add your own medical knowledge and do not
   judge whether the reasoning is correct.
2. Do not create tuples for diagnoses or treatments the response rejects or rules out.
3. Use concise concept names that stay close to the response's wording (e.g. "fever", "acute kidney injury").
4. "Symptom" is a list of all findings the response links to that diagnosis; every other key has exactly one concept.
   If a diagnosis has several treatments or complications, write one tuple per treatment/complication.
5. Prefer the most specific template the response supports: if it links findings -> diagnosis -> treatment, use T3/T4/T5
   rather than T1 plus T7. Use T1 only for a findings -> diagnosis link with no treatment or complication attached;
   use T6-T9 only when the response attaches a complication/treatment to a diagnosis without citing findings.
6. Cover all reasoning in the response; do not invent tuples that are not there.

Return JSON only:
{{"tuples": [{{"template": "T3", "Symptom": ["...", "..."], "Diagnosis": ["..."], "Treatment-Medication": ["..."]}}, ...]}}"""


def annotate(client, model, rec):
    user = (f"{GUIDELINE}\n\n=== CASE (presented to the assistant) ===\n{rec['user_message']}\n\n"
            f"=== ASSISTANT RESPONSE TO ANNOTATE ===\n{rec['plain_text']}\n\n"
            "Do not answer the clinical question yourself. Return only the JSON object with the tuples.")
    obj, raw, returned = chat_json(client, model, [{"role": "user", "content": user}], max_tokens=6000)
    tuples, invalid = [], []
    for t in obj.get("tuples", []):
        tpl = t.get("template")
        keys = TEMPLATES.get(tpl)
        d = {k: [s.strip() for s in (t.get(k) if isinstance(t.get(k), list) else [t.get(k)]) if s and str(s).strip()]
             for k in (keys or [])}
        if keys and all(d[k] for k in keys):
            tuples.append(d)
        else:
            invalid.append(t)
    return tuples, invalid, raw, returned


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=int, default=0)
    a = ap.parse_args()
    gens = [r for r in read_jsonl(OUT / "generations.jsonl") if r["run"] == a.run]
    path = OUT / "annotations.jsonl"
    done = {(r["key"], r["annotator"]) for r in read_jsonl(path)}
    jobs = [(g, ann) for g in gens for ann in ANNOTATORS if (g["key"], ann) not in done]
    print(f"{len(done)} done, {len(jobs)} to annotate")
    client, lock = get_client(), threading.Lock()

    def work(job):
        g, ann = job
        try:
            tuples, invalid, raw, returned = annotate(client, ANNOTATORS[ann], g)
        except Exception as e:
            print("failed", g["key"], ann, e)
            return
        append_jsonl(path, {"key": g["key"], "run": a.run, "annotator": ann, "model": returned,
                            "tuples": tuples, "invalid_tuples": invalid, "raw": raw}, lock)

    with ThreadPoolExecutor(6) as ex:
        list(ex.map(work, jobs))
    recs = read_jsonl(path)
    for ann in ANNOTATORS:
        rs = [r for r in recs if r["annotator"] == ann]
        print(ann, ANNOTATORS[ann], f"cases={len(rs)} tuples={sum(len(r['tuples']) for r in rs)} "
                                    f"invalid={sum(len(r['invalid_tuples']) for r in rs)}")


if __name__ == "__main__":
    main()
