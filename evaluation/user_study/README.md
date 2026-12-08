# Experiment B – comparative user study (MedCheck vs text-only chat)

Within-subject: each participant does 1 practice case + 2 study cases per interface (practice case 16 before each
block; sets: set1 = 112 (LLM wrong), 108 (LLM correct); set2 = 94 (wrong), 83 (correct)). Interface order and the
set–interface assignment follow a 4-sequence Latin square by participant number (P01, P02, ...); the order of the two
cases within a set alternates. Backup cases: 36, 74 (wrong), 4 (correct).

## Materials
| step | script | output |
|---|---|---|
| 1 | `simulate_dialogues.py` | `outputs/dialogues.jsonl` (4-turn consultations for the 105 clinical items, gpt-4o-mini, T=0) |
| 2 | `analyze_cases.py` | `outputs/case_candidates.csv` (LLM reviewer notes for case selection) |
| 3 | `precompute_cases.py` | `materials/case_<key>.json` (MedCheck structure, evidence, checks, highlights) |
| – | `case_selection_for_review.md` | document for the clinician who confirms the cases |

`study_config.json` holds the plan, the per-case questions, NASA-TLX and the Likert items.

## Running a session
Credentials (OPENAI_API_KEY, OPENAI_BASE_URL, UMLS_API_KEY, SERPER_API_KEY) are read from the repository-level `.env`.
The DrugBank database is expected at `backend/database/full_database.db` (gitignored; indexed copy of DrugBank 5.1.11).

```bash
cd backend && python3 -m medcheck.server            # API on :8047
cd frontend && NODE_ENV=development npx webpack serve # UI on :8042 (proxies /api to :8047)
```
Open http://localhost:8042, enter the participant ID (P01 ...). Experimenter previews: `/medcheck/<key>`, `/baseline/<key>`.
For remote sessions, `cd frontend && npm run build` and serve everything from the Flask server on :8047.

Responses and interaction events are written to `study_data/<participant>.jsonl` (gitignored). Progress within a
session is kept in the browser (localStorage), so a reload resumes at the current step.
