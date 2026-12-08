# Experiment A – tuple extraction, verification-based (30 responses, openai/gpt-4o-mini, T = 0.0)

Status: PRELIMINARY: 19 of 19 disputed items undecided; ranges show undecided items resolved against / in favour of the system

Judges: A = anthropic/claude-opus-5.5, B = google/gemini-3.1-pro-preview

## Agreement between the two judges

| item | n | % agreement | Cohen's κ | Gwet's AC1 |
|---|---|---|---|---|
| element.supported | 215 | 99.5% | 0.976 | 0.994 |
| element.category_correct | 215 | 99.1% | 0.746 | 0.990 |
| tuple.link_asserted | 59 | 98.3% | 0.961 | 0.970 |
| coverage.main_diagnosis | 30 | 93.3% | 0.000 | 0.932 |
| coverage.final_answer | 30 | 100.0% | 1.000 | 1.000 |
| coverage.management | 30 | 96.7% | 0.939 | 0.959 |
| coverage.complications | 30 | 76.7% | 0.683 | 0.693 |
| coverage.key_findings | 30 | 83.3% | 0.246 | 0.821 |

Disputed items sent to human review: 19; spot-check tuples: 11 (checked so far: 0)

## Accuracy

Tuple accuracy: **62.7% – 64.4%** (n = 59 tuples)

| template | n | tuple accuracy |
|---|---|---|
| T1 ('Symptom', 'Diagnosis') | 3 | 100.0% |
| T2 ('Symptom', 'Diagnosis', 'Complication') | 10 | 50.0% – 60.0% |
| T3 ('Symptom', 'Diagnosis', 'Treatment-Medication') | 7 | 57.1% |
| T4 ('Symptom', 'Diagnosis', 'Treatment-Examination') | 9 | 100.0% |
| T5 ('Symptom', 'Diagnosis', 'Treatment-Other') | 4 | 100.0% |
| T6 ('Diagnosis', 'Complication') | 6 | 50.0% |
| T7 ('Diagnosis', 'Treatment-Medication') | 7 | 42.9% |
| T8 ('Diagnosis', 'Treatment-Examination') | 10 | 50.0% |
| T9 ('Diagnosis', 'Treatment-Other') | 3 | 33.3% |

| element category | n | supported by response | category correct |
|---|---|---|---|
| Symptom | 90 | 100.0% | 100.0% |
| Diagnosis | 60 | 100.0% | 100.0% |
| Complication | 21 | 61.9% – 66.7% | 95.2% |
| Treatment-Medication | 17 | 52.9% | 82.4% – 88.2% |
| Treatment-Examination | 20 | 70.0% | 100.0% |
| Treatment-Other | 7 | 71.4% | 85.7% – 100.0% |
| all | 215 | 88.8% – 89.3% | 97.7% – 98.6% |

Errors (a tuple can have several):

- element not in response: 19
- relation not asserted: 19
- category error: 5

## Completeness (coverage of the response by the tuple set)

| item | applicable | score (covered=1, partial=0.5) | fully covered | distribution |
|---|---|---|---|---|
| main_diagnosis | 30 | 96.7% – 100.0% | 93.3% – 100.0% | {'covered': 28, 'partial': 2} |
| final_answer | 30 | 100.0% | 100.0% | {'covered': 30} |
| management | 23 | 89.1% – 91.3% | 78.3% – 82.6% | {'not_applicable': 7, 'covered': 18, 'partial': 5} |
| complications | 16 | 50.0% – 55.0% | 31.2% – 40.0% | {'covered': 5, 'not_applicable': 14, 'partial': 6, 'not_covered': 5} |
| key_findings | 30 | 50.0% – 58.3% | 3.3% – 16.7% | {'partial': 28, 'covered': 1, 'not_covered': 1} |

## Run-to-run consistency

5 runs × 30 cases, mean pairwise Jaccard (mean ± SD across cases)

| | fuzzy match | exact (normalised string) |
|---|---|---|
| entities | 0.667 ± 0.216 | 0.590 ± 0.216 |
| tuples | 0.473 ± 0.338 | 0.258 ± 0.269 |

Mean SD of the number of tuples per response across runs: 0.48
