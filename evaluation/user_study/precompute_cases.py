"""Precompute MedCheck materials for the comparative user study.

For each selected case, the simulated consultation (outputs/dialogues.jsonl) is processed by the MedCheck
pipeline (evidence retrieval, within-tuple checks, cross-tuple conflicts, source highlights). Participants
then see exactly the same responses and the same evidence, and sessions do not depend on live API calls.

Usage: python precompute_cases.py [--keys 16,112,108,94,83,36,74,4]
Output: materials/case_<key>.json
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "backend"))
sys.path.insert(0, str(HERE.parent / "tuple_extraction"))
from common import load_cases, read_jsonl  # noqa: E402
from medcheck.pipeline import process  # noqa: E402

ROLES = {16: "practice", 112: "set1", 108: "set1", 94: "set2", 83: "set2", 36: "backup", 74: "backup", 4: "backup"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keys", default=",".join(str(k) for k in ROLES))
    a = ap.parse_args()
    keys = [int(k) for k in a.keys.split(",")]
    cases = {c["key"]: c for c in load_cases()}
    dlg = {r["key"]: r for r in read_jsonl(HERE / "outputs" / "dialogues.jsonl")}
    out_dir = HERE / "materials"
    out_dir.mkdir(exist_ok=True)
    for k in keys:
        d, c = dlg[k], cases[k]
        res = process(d["turns"])
        res.update({"key": k, "role": ROLES.get(k, "other"), "question": c["question"], "options": c["options"],
                    "selected_option": d["selected"], "correct_option": d["correct_option"],
                    "answer_correct": d["answer_correct"], "model": d["model"], "temperature": d["temperature"]})
        (out_dir / f"case_{k}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
        v = res["views"][-1]
        print(f"case {k}: {len(res['nodes'])} nodes, {sum(e['status'] == 'confirmed' for e in v['edges'])}/"
              f"{len(v['edges'])} confirmed edges, {len(v['conflicts'])} conflicts")


if __name__ == "__main__":
    main()
