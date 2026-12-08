"""Step 1: screen the 122 USMLE Step 3 items for clinical-reasoning suitability, then sample N cases.

An LLM screener labels each item; items about biostatistics, epidemiology, ethics,
communication or health-system policy are excluded (they contain no symptom ->
diagnosis -> treatment reasoning). Cases used in the temperature pilot are excluded
because the JSON formatting constraint was tuned on them.

Usage: python select_cases.py --n 30 --seed 2026
Outputs: outputs/case_screening.jsonl, outputs/selected_cases.json
"""
import argparse
import json
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import chat_json, get_client, load_cases, read_jsonl

OUT = Path(__file__).parent / "outputs"
SCREENER = "anthropic/claude-opus-5.5"
PILOT_KEYS = {15, 40, 64, 121, 65, 82}

PROMPT = """You are screening USMLE Step 3 questions for a study on clinical reasoning.
A question is SUITABLE if answering it requires reasoning about a patient's clinical findings
(symptoms, signs, test results) toward a diagnosis, complication, or treatment/management decision.
A question is NOT SUITABLE if it mainly tests biostatistics, epidemiology, study design, medical ethics,
law, communication skills, or health-system policy, even if a patient is mentioned.

Question stem: {stem}
Question: {question}
Options: {options}

Answer with JSON only: {{"suitable": true or false, "category": "<one of: clinical, biostatistics, epidemiology, ethics_law, communication, health_system, other>", "reason": "<one sentence>"}}"""


def screen(client, case):
    msg = PROMPT.format(stem=case["question_stem"], question=case["question"], options="; ".join(case["options"]))
    obj, _, model = chat_json(client, SCREENER, [{"role": "user", "content": msg}], max_tokens=800)
    return {"key": case["key"], "screener": model, **obj}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--seed", type=int, default=2026)
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    cases = load_cases()
    path = OUT / "case_screening.jsonl"
    done = {r["key"]: r for r in read_jsonl(path)}
    todo = [c for c in cases if c["key"] not in done]
    if todo:
        client = get_client()
        def safe(c):
            try:
                return screen(client, c)
            except Exception as e:
                print("screen failed", c["key"], e)
                return None
        with ThreadPoolExecutor(4) as ex:
            for r in ex.map(safe, todo):
                if r:
                    done[r["key"]] = r
        with open(path, "w") as f:
            for k in sorted(done):
                f.write(json.dumps(done[k], ensure_ascii=False) + "\n")

    if len(done) < len(cases):
        raise SystemExit(f"{len(cases) - len(done)} cases not screened yet; rerun to resume")
    eligible = sorted(k for k, r in done.items() if r["suitable"] and k not in PILOT_KEYS)
    from collections import Counter
    print("screening:", Counter(r["category"] for r in done.values()))
    print(f"suitable={sum(r['suitable'] for r in done.values())}, eligible after excluding pilot={len(eligible)}")
    selected = sorted(random.Random(a.seed).sample(eligible, a.n))
    json.dump({"seed": a.seed, "screener": SCREENER, "excluded_pilot_keys": sorted(PILOT_KEYS),
               "n_eligible": len(eligible), "selected_keys": selected},
              open(OUT / "selected_cases.json", "w"), indent=2)
    print("selected:", selected)


if __name__ == "__main__":
    main()
