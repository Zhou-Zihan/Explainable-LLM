# Experiment A – tuple extraction (n = 30 cases, model openai/gpt-4o-mini, T = 0.0)

## Agreement between the two LLM annotators
- Entity category Cohen's κ = 0.983 (over 297 entities found by both)
- Entity F1 (type-sensitive) = 0.780
- Tuple F1 = 0.496 (A 125, B 109, agreed 58)
- Human review: 0/118 disputed tuples decided; spot check 0 items

## Extraction accuracy – reference = agreed tuples only (preliminary, before human review)

Entity level

| | P | R | F1 | TP | #system | #reference |
|---|---|---|---|---|---|---|
| Symptom | 0.578 | 0.315 | 0.408 | 52 | 90 | 165 |
| Diagnosis | 0.529 | 0.419 | 0.468 | 18 | 34 | 43 |
| Complication | 0.150 | 0.200 | 0.171 | 3 | 20 | 15 |
| Treatment-Medication | 0.294 | 0.833 | 0.435 | 5 | 17 | 6 |
| Treatment-Examination | 0.350 | 0.875 | 0.500 | 7 | 20 | 8 |
| Treatment-Other | 0.429 | 0.500 | 0.462 | 3 | 7 | 6 |
| micro | 0.468 | 0.362 | 0.408 | 88 | 188 | 243 |

Relation level (tuples decomposed into binary relations; robust to template granularity)

| | P | R | F1 | TP | #system | #reference |
|---|---|---|---|---|---|---|
| Symptom->Diagnosis | 0.348 | 0.168 | 0.227 | 32 | 92 | 190 |
| Diagnosis->Complication | 0.150 | 0.200 | 0.171 | 3 | 20 | 15 |
| Diagnosis->Treatment-Medication | 0.294 | 0.833 | 0.435 | 5 | 17 | 6 |
| Diagnosis->Treatment-Examination | 0.190 | 0.400 | 0.258 | 4 | 21 | 10 |
| Diagnosis->Treatment-Other | 0.429 | 0.429 | 0.429 | 3 | 7 | 7 |
| micro | 0.299 | 0.206 | 0.244 | 47 | 157 | 228 |

Tuple level (strict: same template, all slots match)

| | P | R | F1 | TP | #system | #reference |
|---|---|---|---|---|---|---|
| T1 | 0.333 | 0.050 | 0.087 | 1 | 3 | 20 |
| T2 | 0.200 | 0.400 | 0.267 | 2 | 10 | 5 |
| T3 | 0.286 | 0.333 | 0.308 | 2 | 7 | 6 |
| T4 | 0.333 | 0.333 | 0.333 | 3 | 9 | 9 |
| T5 | 0.500 | 0.286 | 0.364 | 2 | 4 | 7 |
| T6 | 0.000 | 0.000 | 0.000 | 0 | 6 | 10 |
| T7 | 0.000 | – | – | 0 | 7 | 0 |
| T8 | 0.000 | 0.000 | 0.000 | 0 | 10 | 1 |
| T9 | 0.000 | – | – | 0 | 3 | 0 |
| micro | 0.169 | 0.172 | 0.171 | 10 | 59 | 58 |

## Extraction accuracy – reference = agreed + all disputed tuples (preliminary upper bound of reference)

Entity level

| | P | R | F1 | TP | #system | #reference |
|---|---|---|---|---|---|---|
| Symptom | 0.744 | 0.264 | 0.390 | 67 | 90 | 254 |
| Diagnosis | 0.794 | 0.273 | 0.406 | 27 | 34 | 99 |
| Complication | 0.450 | 0.158 | 0.234 | 9 | 20 | 57 |
| Treatment-Medication | 0.412 | 0.636 | 0.500 | 7 | 17 | 11 |
| Treatment-Examination | 0.600 | 0.632 | 0.615 | 12 | 20 | 19 |
| Treatment-Other | 0.571 | 0.286 | 0.381 | 4 | 7 | 14 |
| micro | 0.670 | 0.278 | 0.393 | 126 | 188 | 454 |

Relation level (tuples decomposed into binary relations; robust to template granularity)

| | P | R | F1 | TP | #system | #reference |
|---|---|---|---|---|---|---|
| Symptom->Diagnosis | 0.620 | 0.154 | 0.246 | 57 | 92 | 371 |
| Diagnosis->Complication | 0.350 | 0.109 | 0.167 | 7 | 20 | 64 |
| Diagnosis->Treatment-Medication | 0.412 | 0.500 | 0.452 | 7 | 17 | 14 |
| Diagnosis->Treatment-Examination | 0.429 | 0.290 | 0.346 | 9 | 21 | 31 |
| Diagnosis->Treatment-Other | 0.429 | 0.167 | 0.240 | 3 | 7 | 18 |
| micro | 0.529 | 0.167 | 0.253 | 83 | 157 | 498 |

Tuple level (strict: same template, all slots match)

| | P | R | F1 | TP | #system | #reference |
|---|---|---|---|---|---|---|
| T1 | 0.667 | 0.049 | 0.091 | 2 | 3 | 41 |
| T2 | 0.300 | 0.111 | 0.162 | 3 | 10 | 27 |
| T3 | 0.429 | 0.250 | 0.316 | 3 | 7 | 12 |
| T4 | 0.778 | 0.241 | 0.368 | 7 | 9 | 29 |
| T5 | 0.500 | 0.143 | 0.222 | 2 | 4 | 14 |
| T6 | 0.167 | 0.024 | 0.042 | 1 | 6 | 42 |
| T7 | 0.000 | 0.000 | 0.000 | 0 | 7 | 3 |
| T8 | 0.000 | 0.000 | 0.000 | 0 | 10 | 4 |
| T9 | 0.000 | 0.000 | 0.000 | 0 | 3 | 4 |
| micro | 0.305 | 0.102 | 0.153 | 18 | 59 | 176 |

## Run-to-run consistency
5 runs × 30 cases, mean pairwise Jaccard (mean ± SD across cases)

| | fuzzy match | exact (normalised string) |
|---|---|---|
| entities | 0.667 ± 0.216 | 0.590 ± 0.216 |
| tuples | 0.473 ± 0.338 | 0.258 ± 0.269 |

## Error analysis (reference = agreed)

| side | error | count |
|---|---|---|
| reference (recall error) | missed tuple: element absent | 37 |
| reference (recall error) | missed tuple: relation absent | 11 |
| system (precision error) | category error | 2 |
| system (precision error) | unsupported element (not in reference) | 42 |
| system (precision error) | wrong connection | 5 |
