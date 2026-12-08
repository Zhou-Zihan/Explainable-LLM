"""Step 2: run MedCheck's response generation + tuple extraction on the selected cases.

Each case is answered `--runs` times with the system prompt in backend/ (same
messages and parser as backend/app_run.py). Run 0 is the response that gets
annotated; runs 0..R-1 are used for run-to-run consistency. Resumable.

Usage: python run_generation.py --runs 5
Output: outputs/generations.jsonl  (one record per case x run)
"""
import argparse
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json

from common import (append_jsonl, case_to_user_message, get_client, load_cases,
                    parse_response, read_jsonl, system_messages)

OUT = Path(__file__).parent / "outputs"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--model", default="openai/gpt-4o-mini")
    ap.add_argument("--temperature", type=float, default=0.0)
    a = ap.parse_args()

    keys = json.load(open(OUT / "selected_cases.json"))["selected_keys"]
    cases = {c["key"]: c for c in load_cases()}
    path = OUT / "generations.jsonl"
    done = {(r["key"], r["run"]) for r in read_jsonl(path)}
    jobs = [(k, run) for k in keys for run in range(a.runs) if (k, run) not in done]
    print(f"{len(done)} done, {len(jobs)} to run")
    client, lock = get_client(), threading.Lock()
    prefix = system_messages()

    def work(job):
        k, run = job
        msgs = prefix + [{"role": "user", "content": case_to_user_message(cases[k])}]
        for attempt in range(4):
            try:
                r = client.chat.completions.create(model=a.model, messages=msgs,
                                                   temperature=a.temperature, max_tokens=2048)
                break
            except Exception as e:
                err = e
        else:
            print("failed", job, err)
            return
        text = r.choices[0].message.content
        append_jsonl(path, {"key": k, "run": run, "model_requested": a.model, "model_returned": r.model,
                            "temperature": a.temperature, "user_message": msgs[-1]["content"],
                            "raw": text, **parse_response(text)}, lock)

    with ThreadPoolExecutor(8) as ex:
        list(ex.map(work, jobs))
    recs = read_jsonl(path)
    print(f"total records: {len(recs)}; without tuples: {sum(not r['reasoning_tuples'] for r in recs)}")


if __name__ == "__main__":
    main()
