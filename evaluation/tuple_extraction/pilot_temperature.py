"""Pilot: compare temperature 0.7 vs 0 on a few random cases.

Usage: python pilot_temperature.py --n-cases 6 --runs 3
Writes raw outputs to outputs/pilot_temperature.jsonl and prints a summary.
"""
import argparse
import json
import random
import statistics as st
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import (case_to_user_message, entity_set, get_client, load_cases,
                    mean_pairwise_jaccard, parse_response, system_messages,
                    template_of, tuple_set)

OUT = Path(__file__).parent / "outputs"


def call(client, model, case, temp, run):
    msgs = system_messages() + [{"role": "user", "content": case_to_user_message(case)}]
    r = client.chat.completions.create(model=model, messages=msgs, temperature=temp, max_tokens=2048)
    text = r.choices[0].message.content
    return {"key": case["key"], "temperature": temp, "run": run, "model_requested": model,
            "model_returned": r.model, "raw": text, **parse_response(text)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-cases", type=int, default=6)
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--model", default="gpt-3.5-turbo")
    ap.add_argument("--seed", type=int, default=2026)
    a = ap.parse_args()

    cases = random.Random(a.seed).sample(load_cases(), a.n_cases)
    client = get_client()
    jobs = [(c, t, r) for c in cases for t in (0.7, 0.0) for r in range(a.runs)]
    with ThreadPoolExecutor(8) as ex:
        results = list(ex.map(lambda j: call(client, a.model, *j), jobs))

    OUT.mkdir(exist_ok=True)
    with open(OUT / "pilot_temperature.jsonl", "w") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print("cases:", [c["key"] for c in cases], "| model returned:", {r["model_returned"] for r in results})
    for temp in (0.7, 0.0):
        rs = [r for r in results if r["temperature"] == temp]
        n_t = [len(r["reasoning_tuples"]) for r in rs]
        all_t = [t for r in rs for t in r["reasoning_tuples"]]
        conform = sum(template_of(t) is not None for t in all_t) / max(len(all_t), 1)
        empty = sum(n == 0 for n in n_t)
        fails = sum(len(r["parse_failures"]) for r in rs)
        ent_j, tup_j = [], []
        for c in cases:
            cr = [r for r in rs if r["key"] == c["key"]]
            ent_j.append(mean_pairwise_jaccard([entity_set(r["reasoning_tuples"]) for r in cr]))
            tup_j.append(mean_pairwise_jaccard([tuple_set(r["reasoning_tuples"]) for r in cr]))
        print(f"\nT={temp}: responses={len(rs)}  no-tuple responses={empty}  JSON parse failures={fails}")
        print(f"  tuples/response mean={st.mean(n_t):.1f} (min {min(n_t)}, max {max(n_t)})")
        print(f"  template conformance={conform:.2%}")
        print(f"  run-to-run Jaccard: entity={st.mean(ent_j):.3f}  tuple={st.mean(tup_j):.3f}")


if __name__ == "__main__":
    main()
