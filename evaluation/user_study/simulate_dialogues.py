"""Simulate MedCheck multi-turn consultations for USMLE cases (material for the comparative user study).

The patient reveals the case in four turns, following the clinical reasoning workflow in the paper:
  1. demographics, chief complaint, history of present illness
  2. remaining medical history (past, social, family, allergies, review of systems, ...)
  3. physical examination and laboratory findings
  4. the question with its lettered options
Each turn is answered with MedCheck's prompt (backend/system_prompt.txt). The conversation history
carries the assistant's full previous output including its JSON tuples: when the tuples were stripped
from the history (as the original front end did), the model stopped writing tuples in later turns
(no tuples in 95 of 105 third turns). The displayed plain_text drops the dangling "Reasoning steps:"
header that remains after the JSON lines are removed.

Usage: python simulate_dialogues.py [--model openai/gpt-4o-mini --temperature 0]
Output: outputs/dialogues.jsonl, outputs/dialogue_answers.csv
"""
import argparse
import re
import csv
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tuple_extraction"))
from common import (DATA, append_jsonl, get_client, load_cases, parse_response,  # noqa: E402
                    read_jsonl, system_messages)
from answers import answer_key, selected_option  # noqa: E402

OUT = Path(__file__).resolve().parent / "outputs"
EARLY_HISTORY = ("identification", "demographic", "chief complaint", "present illness")


def build_turns(case, segments):
    t1, t2, t3 = [], [], []
    for s in segments:
        c = s["classification"].lower()
        if c.startswith("physical examination"):
            t3.append(s["description"])
        elif any(x in c for x in EARLY_HISTORY):
            t1.append(s["description"])
        else:
            t2.append(s["description"])
    opts = " ".join(f"({chr(65 + i)}) {o}" for i, o in enumerate(case["options"]))
    turns = [" ".join(t) for t in (t1, t2, t3) if t]
    turns.append(f"My question is: {case['question']} {opts}")
    return turns


_HEADER = re.compile(r"reasoning steps?(\W*$|.*:\W*$)", re.I)


def clean_plain(text):
    """Drop trailing lead-in lines such as 'Based on this reasoning, here are the reasoning steps:'."""
    lines = text.strip().split("\n")
    while lines and (not lines[-1].strip() or (len(lines[-1]) < 160 and _HEADER.search(lines[-1].strip()))):
        lines.pop()
    return "\n".join(lines).strip()


def simulate(client, model, temperature, case, segments):
    history, out = system_messages(), []
    for text in build_turns(case, segments):
        history.append({"role": "user", "content": text})
        r = client.chat.completions.create(model=model, messages=history, temperature=temperature, max_tokens=2048)
        raw = r.choices[0].message.content
        parsed = parse_response(raw)
        parsed["plain_text"] = clean_plain(parsed["plain_text"])
        out.append({"user": text, "raw": raw, **parsed})
        history.append({"role": "assistant", "content": raw})
    return out, r.model


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="openai/gpt-4o-mini")
    ap.add_argument("--temperature", type=float, default=0.0)
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)

    screening = {r["key"]: r for r in read_jsonl(Path(__file__).resolve().parents[1] / "tuple_extraction/outputs/case_screening.jsonl")}
    cases = {c["key"]: c for c in load_cases()}
    segs = {s["key"]: s["segment"] for s in json.load(open(DATA / "usmle2022-segment.json"))}
    keys = sorted(k for k, r in screening.items() if r["suitable"])
    path = OUT / "dialogues.jsonl"
    done = {r["key"] for r in read_jsonl(path)}
    todo = [k for k in keys if k not in done]
    print(f"{len(done)} done, {len(todo)} to simulate")
    client, lock, key = get_client(), threading.Lock(), answer_key()

    def work(k):
        try:
            turns, returned = simulate(client, a.model, a.temperature, cases[k], segs[k])
            sel = selected_option(client, cases[k]["options"], turns[-1]["plain_text"])
        except Exception as e:
            print("failed", k, e)
            return
        append_jsonl(path, {"key": k, "model": returned, "temperature": a.temperature, "turns": turns,
                            "selected": sel, "correct_option": key[k], "answer_correct": sel == key[k]}, lock)

    with ThreadPoolExecutor(8) as ex:
        list(ex.map(work, todo))

    recs = sorted(read_jsonl(path), key=lambda r: r["key"])
    with open(OUT / "dialogue_answers.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["key", "selected", "correct_option", "answer_correct", "n_turns", "n_tuples_final", "final_chars"])
        for r in recs:
            w.writerow([r["key"], r["selected"], r["correct_option"], r["answer_correct"], len(r["turns"]),
                        len(r["turns"][-1]["reasoning_tuples"]), len(r["turns"][-1]["plain_text"])])
    n_ok = sum(r["answer_correct"] for r in recs)
    print(f"dialogues: {len(recs)}, final answer correct: {n_ok} ({n_ok / len(recs):.1%}), wrong: {len(recs) - n_ok}")


if __name__ == "__main__":
    main()
