# Robustness checks (exploratory)

All analyses here were chosen after the results had been seen.

## 1. Clustering by respondent (exploratory): 28 respondents, 55 requests

| Comparison | Measure | n | First | Second | b | c | McNemar p | Sign-flip p (respondent) |
|---|---|---|---|---|---|---|---|---|
| Hybrid vs Formalizer | correct | 30 | 21 | 27 | 1 | 7 | 0.0703 | 0.0703 |
| Hybrid vs Formalizer | false_stops | 30 | 4 | 0 | 4 | 0 | 0.125 | 0.125 |
| Hybrid vs Formalizer | correct_stops | 25 | 17 | 3 | 14 | 0 | 0.000122 | 0.000488 |
| Formalizer+Stop vs Formalizer | correct | 30 | 19 | 27 | 0 | 8 | 0.00781 | 0.00781 |
| Formalizer+Stop vs Formalizer | false_stops | 30 | 9 | 0 | 9 | 0 | 0.00391 | 0.00391 |
| Formalizer+Stop vs Formalizer | correct_stops | 25 | 20 | 3 | 17 | 0 | 1.53e-05 | 6.1e-05 |
| Formalizer+Stop vs Hybrid | correct | 30 | 19 | 21 | 2 | 4 | 0.688 | 0.688 |
| Formalizer+Stop vs Hybrid | false_stops | 30 | 9 | 4 | 5 | 0 | 0.0625 | 0.0625 |
| Formalizer+Stop vs Hybrid | correct_stops | 25 | 20 | 17 | 5 | 2 | 0.453 | 0.453 |
| qwen3-8b: F+S vs F | correct | 30 | 5 | 8 | 1 | 4 | 0.375 | 0.5 |
| qwen3-8b: F+S vs F | false_stops | 30 | 7 | 0 | 7 | 0 | 0.0156 | 0.0312 |
| qwen3-8b: F+S vs F | correct_stops | 25 | 12 | 5 | 8 | 1 | 0.0391 | 0.0391 |
| mistral-nemo-12b: F+S vs F | correct | 30 | 0 | 12 | 0 | 12 | 0.000488 | 0.00195 |
| mistral-nemo-12b: F+S vs F | false_stops | 30 | 28 | 0 | 28 | 0 | 7.45e-09 | 1.91e-06 |
| mistral-nemo-12b: F+S vs F | correct_stops | 25 | 23 | 0 | 23 | 0 | 2.38e-07 | 1.53e-05 |

## 2. Label sensitivity, human-written set (exploratory)

### all_cases (0 dropped)

| System | Correct | False stops | Correct stops |
|---|---|---|---|
| Hybrid | 21/30 | 4/30 | 17/25 |
| Formalizer | 27/30 | 0/30 | 3/25 |
| Formalizer+Stop | 19/30 | 9/30 | 20/25 |
| qwen3-8b F | 8/30 | 0/30 | 5/25 |
| qwen3-8b F+S | 5/30 | 7/30 | 12/25 |
| mistral-nemo-12b F | 12/30 | 0/30 | 0/25 |
| mistral-nemo-12b F+S | 0/30 | 28/30 | 23/25 |

| Comparison | Measure | n | First | Second | b | c | McNemar p | Sign-flip p (respondent) |
|---|---|---|---|---|---|---|---|---|
| Hybrid vs Formalizer | correct | 30 | 21 | 27 | 1 | 7 | 0.0703 | 0.0703 |
| Hybrid vs Formalizer | false_stops | 30 | 4 | 0 | 4 | 0 | 0.125 | 0.125 |
| Hybrid vs Formalizer | correct_stops | 25 | 17 | 3 | 14 | 0 | 0.000122 | 0.000488 |
| Formalizer+Stop vs Formalizer | correct | 30 | 19 | 27 | 0 | 8 | 0.00781 | 0.00781 |
| Formalizer+Stop vs Formalizer | false_stops | 30 | 9 | 0 | 9 | 0 | 0.00391 | 0.00391 |
| Formalizer+Stop vs Formalizer | correct_stops | 25 | 20 | 3 | 17 | 0 | 1.53e-05 | 6.1e-05 |
| Formalizer+Stop vs Hybrid | correct | 30 | 19 | 21 | 2 | 4 | 0.688 | 0.688 |
| Formalizer+Stop vs Hybrid | false_stops | 30 | 9 | 4 | 5 | 0 | 0.0625 | 0.0625 |
| Formalizer+Stop vs Hybrid | correct_stops | 25 | 20 | 17 | 5 | 2 | 0.453 | 0.453 |
| qwen3-8b: F+S vs F | correct | 30 | 5 | 8 | 1 | 4 | 0.375 | 0.5 |
| qwen3-8b: F+S vs F | false_stops | 30 | 7 | 0 | 7 | 0 | 0.0156 | 0.0312 |
| qwen3-8b: F+S vs F | correct_stops | 25 | 12 | 5 | 8 | 1 | 0.0391 | 0.0391 |
| mistral-nemo-12b: F+S vs F | correct | 30 | 0 | 12 | 0 | 12 | 0.000488 | 0.00195 |
| mistral-nemo-12b: F+S vs F | false_stops | 30 | 28 | 0 | 28 | 0 | 7.45e-09 | 1.91e-06 |
| mistral-nemo-12b: F+S vs F | correct_stops | 25 | 23 | 0 | 23 | 0 | 2.38e-07 | 1.53e-05 |

### without_one_or_undecided_service (8 dropped)

| System | Correct | False stops | Correct stops |
|---|---|---|---|
| Hybrid | 21/30 | 4/30 | 14/17 |
| Formalizer | 27/30 | 0/30 | 2/17 |
| Formalizer+Stop | 19/30 | 9/30 | 15/17 |
| qwen3-8b F | 8/30 | 0/30 | 0/17 |
| qwen3-8b F+S | 5/30 | 7/30 | 7/17 |
| mistral-nemo-12b F | 12/30 | 0/30 | 0/17 |
| mistral-nemo-12b F+S | 0/30 | 28/30 | 15/17 |

| Comparison | Measure | n | First | Second | b | c | McNemar p | Sign-flip p (respondent) |
|---|---|---|---|---|---|---|---|---|
| Hybrid vs Formalizer | correct | 30 | 21 | 27 | 1 | 7 | 0.0703 | 0.0703 |
| Hybrid vs Formalizer | false_stops | 30 | 4 | 0 | 4 | 0 | 0.125 | 0.125 |
| Hybrid vs Formalizer | correct_stops | 17 | 14 | 2 | 12 | 0 | 0.000488 | 0.00195 |
| Formalizer+Stop vs Formalizer | correct | 30 | 19 | 27 | 0 | 8 | 0.00781 | 0.00781 |
| Formalizer+Stop vs Formalizer | false_stops | 30 | 9 | 0 | 9 | 0 | 0.00391 | 0.00391 |
| Formalizer+Stop vs Formalizer | correct_stops | 17 | 15 | 2 | 13 | 0 | 0.000244 | 0.000488 |
| Formalizer+Stop vs Hybrid | correct | 30 | 19 | 21 | 2 | 4 | 0.688 | 0.688 |
| Formalizer+Stop vs Hybrid | false_stops | 30 | 9 | 4 | 5 | 0 | 0.0625 | 0.0625 |
| Formalizer+Stop vs Hybrid | correct_stops | 17 | 15 | 14 | 3 | 2 | 1 | 1 |
| qwen3-8b: F+S vs F | correct | 30 | 5 | 8 | 1 | 4 | 0.375 | 0.5 |
| qwen3-8b: F+S vs F | false_stops | 30 | 7 | 0 | 7 | 0 | 0.0156 | 0.0312 |
| qwen3-8b: F+S vs F | correct_stops | 17 | 7 | 0 | 7 | 0 | 0.0156 | 0.0156 |
| mistral-nemo-12b: F+S vs F | correct | 30 | 0 | 12 | 0 | 12 | 0.000488 | 0.00195 |
| mistral-nemo-12b: F+S vs F | false_stops | 30 | 28 | 0 | 28 | 0 | 7.45e-09 | 1.91e-06 |
| mistral-nemo-12b: F+S vs F | correct_stops | 17 | 15 | 0 | 15 | 0 | 6.1e-05 | 0.000244 |

### without_two_person_request (1 dropped)

| System | Correct | False stops | Correct stops |
|---|---|---|---|
| Hybrid | 20/29 | 4/29 | 17/25 |
| Formalizer | 26/29 | 0/29 | 3/25 |
| Formalizer+Stop | 19/29 | 8/29 | 20/25 |
| qwen3-8b F | 8/29 | 0/29 | 5/25 |
| qwen3-8b F+S | 5/29 | 6/29 | 12/25 |
| mistral-nemo-12b F | 12/29 | 0/29 | 0/25 |
| mistral-nemo-12b F+S | 0/29 | 27/29 | 23/25 |

| Comparison | Measure | n | First | Second | b | c | McNemar p | Sign-flip p (respondent) |
|---|---|---|---|---|---|---|---|---|
| Hybrid vs Formalizer | correct | 29 | 20 | 26 | 1 | 7 | 0.0703 | 0.0703 |
| Hybrid vs Formalizer | false_stops | 29 | 4 | 0 | 4 | 0 | 0.125 | 0.125 |
| Hybrid vs Formalizer | correct_stops | 25 | 17 | 3 | 14 | 0 | 0.000122 | 0.000488 |
| Formalizer+Stop vs Formalizer | correct | 29 | 19 | 26 | 0 | 7 | 0.0156 | 0.0156 |
| Formalizer+Stop vs Formalizer | false_stops | 29 | 8 | 0 | 8 | 0 | 0.00781 | 0.00781 |
| Formalizer+Stop vs Formalizer | correct_stops | 25 | 20 | 3 | 17 | 0 | 1.53e-05 | 6.1e-05 |
| Formalizer+Stop vs Hybrid | correct | 29 | 19 | 20 | 2 | 3 | 1 | 1 |
| Formalizer+Stop vs Hybrid | false_stops | 29 | 8 | 4 | 4 | 0 | 0.125 | 0.125 |
| Formalizer+Stop vs Hybrid | correct_stops | 25 | 20 | 17 | 5 | 2 | 0.453 | 0.453 |
| qwen3-8b: F+S vs F | correct | 29 | 5 | 8 | 1 | 4 | 0.375 | 0.5 |
| qwen3-8b: F+S vs F | false_stops | 29 | 6 | 0 | 6 | 0 | 0.0312 | 0.0625 |
| qwen3-8b: F+S vs F | correct_stops | 25 | 12 | 5 | 8 | 1 | 0.0391 | 0.0391 |
| mistral-nemo-12b: F+S vs F | correct | 29 | 0 | 12 | 0 | 12 | 0.000488 | 0.00195 |
| mistral-nemo-12b: F+S vs F | false_stops | 29 | 27 | 0 | 27 | 0 | 1.49e-08 | 3.81e-06 |
| mistral-nemo-12b: F+S vs F | correct_stops | 25 | 23 | 0 | 23 | 0 | 2.38e-07 | 1.53e-05 |

### without_both (9 dropped)

| System | Correct | False stops | Correct stops |
|---|---|---|---|
| Hybrid | 20/29 | 4/29 | 14/17 |
| Formalizer | 26/29 | 0/29 | 2/17 |
| Formalizer+Stop | 19/29 | 8/29 | 15/17 |
| qwen3-8b F | 8/29 | 0/29 | 0/17 |
| qwen3-8b F+S | 5/29 | 6/29 | 7/17 |
| mistral-nemo-12b F | 12/29 | 0/29 | 0/17 |
| mistral-nemo-12b F+S | 0/29 | 27/29 | 15/17 |

| Comparison | Measure | n | First | Second | b | c | McNemar p | Sign-flip p (respondent) |
|---|---|---|---|---|---|---|---|---|
| Hybrid vs Formalizer | correct | 29 | 20 | 26 | 1 | 7 | 0.0703 | 0.0703 |
| Hybrid vs Formalizer | false_stops | 29 | 4 | 0 | 4 | 0 | 0.125 | 0.125 |
| Hybrid vs Formalizer | correct_stops | 17 | 14 | 2 | 12 | 0 | 0.000488 | 0.00195 |
| Formalizer+Stop vs Formalizer | correct | 29 | 19 | 26 | 0 | 7 | 0.0156 | 0.0156 |
| Formalizer+Stop vs Formalizer | false_stops | 29 | 8 | 0 | 8 | 0 | 0.00781 | 0.00781 |
| Formalizer+Stop vs Formalizer | correct_stops | 17 | 15 | 2 | 13 | 0 | 0.000244 | 0.000488 |
| Formalizer+Stop vs Hybrid | correct | 29 | 19 | 20 | 2 | 3 | 1 | 1 |
| Formalizer+Stop vs Hybrid | false_stops | 29 | 8 | 4 | 4 | 0 | 0.125 | 0.125 |
| Formalizer+Stop vs Hybrid | correct_stops | 17 | 15 | 14 | 3 | 2 | 1 | 1 |
| qwen3-8b: F+S vs F | correct | 29 | 5 | 8 | 1 | 4 | 0.375 | 0.5 |
| qwen3-8b: F+S vs F | false_stops | 29 | 6 | 0 | 6 | 0 | 0.0312 | 0.0625 |
| qwen3-8b: F+S vs F | correct_stops | 17 | 7 | 0 | 7 | 0 | 0.0156 | 0.0156 |
| mistral-nemo-12b: F+S vs F | correct | 29 | 0 | 12 | 0 | 12 | 0.000488 | 0.00195 |
| mistral-nemo-12b: F+S vs F | false_stops | 29 | 27 | 0 | 27 | 0 | 1.49e-08 | 3.81e-06 |
| mistral-nemo-12b: F+S vs F | correct_stops | 17 | 15 | 0 | 15 | 0 | 6.1e-05 | 0.000244 |

## 3. Cost sensitivity (exploratory)

loss = false stops + k x missed stops + m x clear requests answered wrong and not stopped; 0.1 <= k <= 10.

### m=1

| System | Loss |
|---|---|
| Hybrid | 9 + 8k |
| Formalizer | 3 + 22k |
| Formalizer+Stop | 11 + 5k |

| k from | k to | Lowest loss |
|---|---|---|
| 0.1 | 0.4286 | Formalizer |
| 0.4286 | 0.6667 | Hybrid |
| 0.6667 | 10.0 | Formalizer+Stop |

### m=k

| System | Loss |
|---|---|
| Hybrid | 4 + 13k |
| Formalizer | 0 + 25k |
| Formalizer+Stop | 9 + 7k |

| k from | k to | Lowest loss |
|---|---|---|
| 0.1 | 0.3333 | Formalizer |
| 0.3333 | 0.8333 | Hybrid |
| 0.8333 | 10.0 | Formalizer+Stop |

## 4. Sample flow (exploratory)

Formalizer Z3 cross-check: 255 cases, 247 compared, 8 not.

| Case | Set | Status | Reason | Unclear |
|---|---|---|---|---|
| test_S5_004 | test-v4 | clarification | missing:date | True |
| test_S5_014 | test-v4 | clarification | missing:date | True |
| test_S5_019 | test-v4 | clarification | missing:date | True |
| test_S5_024 | test-v4 | clarification | missing:date | True |

Equivalence run: 34 dev + 164 test + 30 real = 228 clear cases.

## 5. The 12 multi-model tests (exploratory appendix table; b = only F+S)

| Model | Set | Test | Measure | n | F+S | F | b | c | p | Holm p |
|---|---|---|---|---|---|---|---|---|---|---|
| qwen3-8b | test-v4 | H1 | correct_stops | 36 | 16 | 2 | 14 | 0 | 0.000122 | 0.000732 |
| qwen3-8b | test-v4 | H2 | false_stops | 164 | 0 | 0 | 0 | 0 | 1 | 1 |
| qwen3-8b | test-v4 | H3 | correct | 164 | 78 | 120 | 2 | 44 | 3.08e-11 | 3.69e-10 |
| qwen3-8b | real-v2 | H1 | correct_stops | 25 | 12 | 5 | 8 | 1 | 0.0391 | 0.117 |
| qwen3-8b | real-v2 | H2 | false_stops | 30 | 7 | 0 | 7 | 0 | 0.0156 | 0.0625 |
| qwen3-8b | real-v2 | H3 | correct | 30 | 5 | 8 | 1 | 4 | 0.375 | 0.75 |
| mistral-nemo-12b | test-v4 | H1 | correct_stops | 36 | 30 | 0 | 30 | 0 | 1.86e-09 | 2.05e-08 |
| mistral-nemo-12b | test-v4 | H2 | false_stops | 164 | 25 | 0 | 25 | 0 | 5.96e-08 | 4.77e-07 |
| mistral-nemo-12b | test-v4 | H3 | correct | 164 | 70 | 108 | 4 | 42 | 5.1e-09 | 5.1e-08 |
| mistral-nemo-12b | real-v2 | H1 | correct_stops | 25 | 23 | 0 | 23 | 0 | 2.38e-07 | 1.67e-06 |
| mistral-nemo-12b | real-v2 | H2 | false_stops | 30 | 28 | 0 | 28 | 0 | 7.45e-09 | 6.71e-08 |
| mistral-nemo-12b | real-v2 | H3 | correct | 30 | 0 | 12 | 0 | 12 | 0.000488 | 0.00244 |
