# Experiment A – reasoning-tuple extraction (verification-based)

Credentials come from the repository-level `.env` (gitignored): `OPENAI_API_KEY`, `OPENAI_BASE_URL`.

| step | script | output (in `outputs/`) |
|---|---|---|
| 0 | `pilot_temperature.py --model openai/gpt-4o-mini` | `pilot_temperature*.jsonl` (6 cases × 3 runs × T∈{0.7, 0}) |
| 1 | `select_cases.py --n 30 --seed 2026` | `case_screening.jsonl`, `selected_cases.json` |
| 2 | `run_generation.py --runs 5` | `generations.jsonl` (30 cases × 5 runs, gpt-4o-mini, T=0) |
| 3 | `verify.py` | `verifications.jsonl` (judges A = Claude Opus 5.5, B = Gemini 3.1 Pro, run 0) |
| 4 | `build_review.py` | `judge_agreement.json`, `human_review.xlsx` |
| 5 | `evaluate.py` | `metrics.json`, `report.md`, `tuple_verdicts.csv`, `omissions.csv` |

All scripts are resumable. After the `decision` / `human_verdict` columns of `human_review.xlsx` are filled,
rerun `evaluate.py`: the ranges in `report.md` collapse to final values.

Design
- Judges see the case, the response text and the system's tuples, and answer fixed questions per element
  (supported by the response? category correct?), per tuple (relation asserted?) and per response (coverage checklist:
  main diagnosis, final answer, management, complications, key findings). They judge faithfulness, not medical correctness.
- Judges are from vendors other than the generator (OpenAI) to limit self-preference bias.
- Items where the judges agree are accepted; disputed items go to human review; 20% of fully agreed tuples are spot-checked.
- Agreement is reported as % agreement, Cohen's κ and Gwet's AC1 (κ collapses when one category dominates).

Notes
- GPT-3.5 Turbo is no longer served by the API provider; `gpt-35-turbo` silently maps to gpt-4.1-mini, so it is not used.
- `backend/system_prompt.txt` now ends with a formatting requirement (explanation first, then one single-line JSON
  object per reasoning step). Without it gpt-4o-mini often wrote tuples as Markdown, which the parser cannot read.
- Pilot cases (15, 40, 64, 65, 82, 121) were used to tune that requirement and are excluded from the sample.
- `legacy_reference_annotation/` and `outputs/archive_v2_reference_annotation/` hold the superseded design where two LLMs
  wrote free-form reference tuples; `outputs/archive_v1_json_only/` holds a discarded run without explanation text.
