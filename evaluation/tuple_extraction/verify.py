"""Step 3: verification-based judging of MedCheck's tuples by two LLM judges.

Each judge sees the case, MedCheck's response text, and the system's tuples (every
element has a fixed id). It answers fixed questions, so the two judges' answers can be
compared item by item:

  per element  - supported:         is the element stated in the response (or, for findings, in the case)?
               - category_correct:  is the element's category right (e.g. a finding labelled Diagnosis is wrong)?
  per tuple    - link_asserted:     does the response assert this relation between the elements?
  per response - coverage checklist: is the response's main diagnosis / final answer / management /
                 complications / key findings represented in the tuples? (+ free-text list of omissions)

Judges assess faithfulness to the response, not medical correctness.

Usage: python verify.py [--runs 0]
Output: outputs/verifications.jsonl (one record per case x run x judge)
"""
import argparse
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import append_jsonl, chat_json, get_client, read_jsonl, template_of

OUT = Path(__file__).parent / "outputs"
# Judges come from vendors other than the generator (OpenAI) to limit self-preference bias.
JUDGES = {"A": "anthropic/claude-opus-5.5", "B": "google/gemini-3.1-pro-preview"}
SLOT_CODE = {"Symptom": "S", "Diagnosis": "D", "Complication": "C",
             "Treatment-Medication": "M", "Treatment-Examination": "E", "Treatment-Other": "O"}
COVERAGE_ITEMS = ["main_diagnosis", "final_answer", "management", "complications", "key_findings"]

INSTRUCTIONS = """You are verifying a structured summary of an AI assistant's clinical reasoning.
The assistant answered a simulated clinical case. A system then represented the assistant's reasoning as
"reasoning tuples". Each tuple links findings (Symptom) to a Diagnosis, and optionally to a Complication or a
Treatment (Treatment-Medication = drug; Treatment-Examination = diagnostic test/exam; Treatment-Other = other
management such as a procedure, surgery, referral, counselling, monitoring).

Judge FAITHFULNESS to the assistant's response only. Do NOT judge whether the medicine is correct.

For every ELEMENT (id like 1.S2):
- "supported": true if the element is stated or directly implied in the ASSISTANT RESPONSE. For Symptom elements,
  also true if the finding appears in the CASE and the response relies on it. False if it appears in neither,
  or if the response explicitly rejects it.
- "category_correct": true if the element belongs to the category of its slot (e.g. a lab finding in the
  Diagnosis slot, or a drug in Treatment-Examination, is false). Judge the category even if unsupported.

For every TUPLE:
- "link_asserted": true if the response asserts this relation: the findings are presented as evidence for the
  diagnosis (most of the listed findings are enough), and the complication/treatment is attached to THIS
  diagnosis. False if the response does not connect them or connects them to a different diagnosis.

COVERAGE of the response by the whole set of tuples, each one of
"covered", "partial", "not_covered", "not_applicable" (the response contains no such content):
- main_diagnosis: the main or working diagnosis the response proposes.
- final_answer: the content of the answer option the response selects (whatever kind of concept it is).
- management: the treatments / examinations / other management the response recommends.
- complications: the complications the response discusses.
- key_findings: the key findings the response cites for its main diagnosis.
Also list "omitted": important reasoning steps in the response that no tuple captures (short phrases; may be empty).

Return JSON only, with every element id and tuple id present exactly once:
{"elements": {"1.S1": {"supported": true, "category_correct": true}, ...},
 "tuples": {"1": {"link_asserted": true}, ...},
 "coverage": {"main_diagnosis": "...", "final_answer": "...", "management": "...", "complications": "...",
              "key_findings": "..."},
 "omitted": ["..."]}"""


def element_ids(tuples):
    """[(tuple_id, element_id, slot, text)] with stable ids, e.g. ('2', '2.S3', 'Symptom', 'fever')."""
    out = []
    for i, t in enumerate(tuples, 1):
        for slot, vals in t.items():
            for j, v in enumerate(vals, 1):
                out.append((str(i), f"{i}.{SLOT_CODE.get(slot, 'X')}{j}", slot, v))
    return out


def render_tuples(tuples):
    lines = []
    for i, t in enumerate(tuples, 1):
        parts = []
        for slot, vals in t.items():
            items = ", ".join(f"[{i}.{SLOT_CODE.get(slot, 'X')}{j}] {v}" for j, v in enumerate(vals, 1))
            parts.append(f"{slot}: {items}")
        lines.append(f"Tuple {i} ({template_of(t) or 'non-template'}): " + " | ".join(parts))
    return "\n".join(lines)


def judge(client, model, rec):
    tuples = rec["reasoning_tuples"]
    prompt = (f"{INSTRUCTIONS}\n\n=== CASE ===\n{rec['user_message']}\n\n"
              f"=== ASSISTANT RESPONSE ===\n{rec['plain_text']}\n\n"
              f"=== REASONING TUPLES TO VERIFY ===\n{render_tuples(tuples)}\n\n"
              "Return only the JSON object.")
    need_e = {e for _, e, _, _ in element_ids(tuples)}
    need_t = {str(i) for i in range(1, len(tuples) + 1)}
    for _ in range(3):
        obj, raw, returned = chat_json(client, model, [{"role": "user", "content": prompt}], max_tokens=8000)
        if need_e <= set(obj.get("elements", {})) and need_t <= set(obj.get("tuples", {})) \
                and all(k in obj.get("coverage", {}) for k in COVERAGE_ITEMS):
            return obj, raw, returned
    raise ValueError("judge output missing ids after 3 attempts")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default="0", help="comma-separated run indices to judge, e.g. 0 or 0,1,2,3,4")
    a = ap.parse_args()
    runs = {int(x) for x in a.runs.split(",")}
    gens = [r for r in read_jsonl(OUT / "generations.jsonl") if r["run"] in runs]
    path = OUT / "verifications.jsonl"
    done = {(r["key"], r["run"], r["judge"]) for r in read_jsonl(path)}
    jobs = [(g, j) for g in gens for j in JUDGES if (g["key"], g["run"], j) not in done]
    print(f"{len(done)} done, {len(jobs)} to judge")
    client, lock = get_client(), threading.Lock()

    def work(job):
        g, j = job
        try:
            obj, raw, returned = judge(client, JUDGES[j], g)
        except Exception as e:
            print("failed", g["key"], g["run"], j, e)
            return
        append_jsonl(path, {"key": g["key"], "run": g["run"], "judge": j, "model": returned,
                            "elements": obj["elements"], "tuples": obj["tuples"], "coverage": obj["coverage"],
                            "omitted": obj.get("omitted", []), "raw": raw}, lock)

    with ThreadPoolExecutor(6) as ex:
        list(ex.map(work, jobs))
    recs = read_jsonl(path)
    for j in JUDGES:
        print(j, JUDGES[j], "responses judged:", sum(r["judge"] == j for r in recs))


if __name__ == "__main__":
    main()
