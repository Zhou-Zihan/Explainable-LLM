"""Characterize simulated dialogues to choose user-study cases.

For every dialogue, an LLM reviewer (Claude Opus 5.5) reports the question type, specialty, whether
medication reasoning is involved, and, for wrong final answers, where the reasoning goes wrong and
whether a medical student could detect it from the dialogue. The output supports, but does not
replace, a clinician's final choice of cases.

Usage: python analyze_cases.py
Output: outputs/case_analysis.jsonl, outputs/case_candidates.csv
"""
import csv
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tuple_extraction"))
from common import append_jsonl, chat_json, get_client, load_cases, read_jsonl  # noqa: E402

OUT = Path(__file__).resolve().parent / "outputs"
REVIEWER = "anthropic/claude-opus-5.5"

PROMPT = """You are a clinician preparing materials for a study in which medical students read an AI assistant's
multi-turn consultation about a USMLE Step 3 case and judge whether its reasoning and final answer are correct.

Original question stem: {stem}
Question: {question}
Options: {options}
Correct answer: ({correct})
The assistant finally selected: ({selected})

Consultation (patient turns and the assistant's replies):
{dialogue}

Return JSON only:
{{"question_type": "diagnosis | next_step_management | pharmacotherapy | mechanism_or_cause | prognosis_or_risk | other",
 "specialty": "<short>",
 "medication_reasoning": true/false (does the case require reasoning about drugs, e.g. choice, contraindication, interaction?),
 "difficulty_for_third_year_students": "easy | medium | hard",
 "error_summary": "<if the final answer is wrong: one or two sentences on what the assistant got wrong; else empty>",
 "error_turn": <turn number (1-4) where the reasoning first goes wrong, or 0 if the answer is correct>,
 "error_detectable": "<if wrong: high | medium | low - how likely a third-year medical student, with web search allowed, can notice the problem from the dialogue; else empty>",
 "reasoning_quality_if_correct": "<if correct: sound | partly_flawed; else empty>",
 "missing_case_info": "<facts from the question stem that never appear in the patient turns and that matter for answering; empty if none>",
 "suitability": 1-5 (5 = an excellent study case: realistic clinical reasoning, a self-contained dialogue, and, if wrong, an identifiable reasoning error rather than obscure trivia),
 "notes": "<one sentence>"}}"""


def render(turns):
    return "\n\n".join(f"[Turn {i} - patient]\n{t['user']}\n\n[Turn {i} - assistant]\n{t['plain_text']}"
                       for i, t in enumerate(turns, 1))


def main():
    cases = {c["key"]: c for c in load_cases()}
    dlg = read_jsonl(OUT / "dialogues.jsonl")
    path = OUT / "case_analysis.jsonl"
    done = {r["key"] for r in read_jsonl(path)}
    client, lock = get_client(), threading.Lock()

    def work(r):
        c = cases[r["key"]]
        msg = PROMPT.format(stem=c["question_stem"], question=c["question"],
                            options="; ".join(f"({chr(65 + i)}) {o}" for i, o in enumerate(c["options"])),
                            correct=r["correct_option"], selected=r["selected"], dialogue=render(r["turns"]))
        try:
            obj, _, model = chat_json(client, REVIEWER, [{"role": "user", "content": msg}], max_tokens=1500)
        except Exception as e:
            print("failed", r["key"], e)
            return
        append_jsonl(path, {"key": r["key"], "reviewer": model, **obj}, lock)

    with ThreadPoolExecutor(6) as ex:
        list(ex.map(work, [r for r in dlg if r["key"] not in done]))

    ana = {r["key"]: r for r in read_jsonl(path)}
    with open(OUT / "case_candidates.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["key", "answer_correct", "selected", "correct_option", "question_type", "specialty",
                    "medication_reasoning", "difficulty", "suitability", "error_turn", "error_detectable",
                    "reasoning_quality_if_correct", "missing_case_info", "dialogue_chars", "question", "error_summary", "notes"])
        for r in sorted(dlg, key=lambda x: x["key"]):
            a = ana.get(r["key"], {})
            w.writerow([r["key"], r["answer_correct"], r["selected"], r["correct_option"], a.get("question_type"),
                        a.get("specialty"), a.get("medication_reasoning"), a.get("difficulty_for_third_year_students"),
                        a.get("suitability"), a.get("error_turn"), a.get("error_detectable"),
                        a.get("reasoning_quality_if_correct"), a.get("missing_case_info"), sum(len(t["plain_text"]) for t in r["turns"]),
                        cases[r["key"]]["question"], a.get("error_summary"), a.get("notes")])
    print("analysed:", len(ana))


if __name__ == "__main__":
    main()
