# Ablation analysis (ABLATION_PLAN.md)

Intent source: extracted_intent; runs with a stored/journalled mismatch: 0.

## Primary: reading on clear requests, F+S against the other (b = only F+S right)

| Test | Model | Set | F+S | Other | b | c | p | Holm (m=12) |
|---|---|---|---|---|---|---|---|---|
| A1 F+S vs NEUTRAL | qwen3-8b | test-v4 | 78 | 64 | 21 | 7 | 0.0125 | 0.0878 |
| A2 F+S vs NO-ORDER | qwen3-8b | test-v4 | 78 | 56 | 23 | 1 | 2.98e-06 | 2.68e-05 |
| A3 F+S vs IRRELEVANT | qwen3-8b | test-v4 | 78 | 109 | 4 | 35 | 3.35e-07 | 3.35e-06 |
| A1 F+S vs NEUTRAL | qwen3-8b | real-v2 | 6 | 5 | 2 | 1 | 1 | 1 |
| A2 F+S vs NO-ORDER | qwen3-8b | real-v2 | 6 | 5 | 1 | 0 | 1 | 1 |
| A3 F+S vs IRRELEVANT | qwen3-8b | real-v2 | 6 | 7 | 1 | 2 | 1 | 1 |
| A1 F+S vs NEUTRAL | mistral-nemo-12b | test-v4 | 87 | 113 | 4 | 30 | 6.16e-06 | 4.93e-05 |
| A2 F+S vs NO-ORDER | mistral-nemo-12b | test-v4 | 87 | 132 | 1 | 46 | 6.82e-13 | 7.5e-12 |
| A3 F+S vs IRRELEVANT | mistral-nemo-12b | test-v4 | 87 | 137 | 0 | 50 | 1.78e-15 | 2.13e-14 |
| A1 F+S vs NEUTRAL | mistral-nemo-12b | real-v2 | 6 | 8 | 1 | 3 | 0.625 | 1 |
| A2 F+S vs NO-ORDER | mistral-nemo-12b | real-v2 | 6 | 12 | 0 | 6 | 0.0312 | 0.188 |
| A3 F+S vs IRRELEVANT | mistral-nemo-12b | real-v2 | 6 | 10 | 1 | 5 | 0.219 | 1 |

## Added text against F (no claim)

| Model | Set | Condition | With text | F | b | c | p |
|---|---|---|---|---|---|---|---|
| qwen3-8b | test-v4 | NEUTRAL | 64 | 120 | 1 | 57 | 4.09e-16 |
| qwen3-8b | test-v4 | IRRELEVANT | 109 | 120 | 4 | 15 | 0.0192 |
| qwen3-8b | real-v2 | NEUTRAL | 5 | 8 | 1 | 4 | 0.375 |
| qwen3-8b | real-v2 | IRRELEVANT | 7 | 8 | 2 | 3 | 1 |
| mistral-nemo-12b | test-v4 | NEUTRAL | 113 | 108 | 20 | 15 | 0.5 |
| mistral-nemo-12b | test-v4 | IRRELEVANT | 137 | 108 | 31 | 2 | 1.31e-07 |
| mistral-nemo-12b | real-v2 | NEUTRAL | 8 | 12 | 1 | 5 | 0.219 |
| mistral-nemo-12b | real-v2 | IRRELEVANT | 10 | 12 | 2 | 4 | 0.688 |

## Same extracted intent, case by case

| Model | Set | Pair | All cases | Clear cases |
|---|---|---|---|---|
| qwen3-8b | test-v4 | FIELDS vs F | 195/200 | 161/164 |
| qwen3-8b | test-v4 | RULE vs F+S | 197/200 | 161/164 |
| qwen3-8b | real-v2 | FIELDS vs F | 48/55 | 25/30 |
| qwen3-8b | real-v2 | RULE vs F+S | 46/55 | 24/30 |
| mistral-nemo-12b | test-v4 | FIELDS vs F | 192/200 | 158/164 |
| mistral-nemo-12b | test-v4 | RULE vs F+S | 192/200 | 156/164 |
| mistral-nemo-12b | real-v2 | FIELDS vs F | 53/55 | 29/30 |
| mistral-nemo-12b | real-v2 | RULE vs F+S | 52/55 | 30/30 |

## Temperature 0

| Model | Set | Condition | Read (clear) | Invented order (clear) | Invented order (all) | False stops | Correct stops | Technical failures |
|---|---|---|---|---|---|---|---|---|
| qwen3-8b | test-v4 | F | 120 | 30 | 41 | 0 | 2 | 0 |
| qwen3-8b | test-v4 | F+S | 78 | 72 | 95 | 0 | 16 | 0 |
| qwen3-8b | test-v4 | FIELDS | 120 | 30 | 41 | 5 | 15 | 0 |
| qwen3-8b | test-v4 | RULE | 78 | 72 | 95 | 0 | 4 | 0 |
| qwen3-8b | test-v4 | NEUTRAL | 64 | 85 | 106 | 0 | 3 | 0 |
| qwen3-8b | test-v4 | NO-ORDER | 56 | 95 | 122 | 0 | 13 | 0 |
| qwen3-8b | test-v4 | IRRELEVANT | 109 | 42 | 58 | 0 | 0 | 0 |
| qwen3-8b | real-v2 | F | 8 | 12 | 18 | 0 | 5 | 0 |
| qwen3-8b | real-v2 | F+S | 6 | 18 | 24 | 7 | 12 | 0 |
| qwen3-8b | real-v2 | FIELDS | 8 | 12 | 18 | 6 | 7 | 0 |
| qwen3-8b | real-v2 | RULE | 6 | 18 | 24 | 0 | 5 | 0 |
| qwen3-8b | real-v2 | NEUTRAL | 5 | 19 | 25 | 0 | 4 | 0 |
| qwen3-8b | real-v2 | NO-ORDER | 5 | 21 | 30 | 6 | 14 | 0 |
| qwen3-8b | real-v2 | IRRELEVANT | 7 | 14 | 19 | 0 | 0 | 0 |
| mistral-nemo-12b | test-v4 | F | 108 | 39 | 54 | 0 | 0 | 0 |
| mistral-nemo-12b | test-v4 | F+S | 87 | 58 | 78 | 25 | 30 | 0 |
| mistral-nemo-12b | test-v4 | FIELDS | 108 | 37 | 51 | 2 | 6 | 0 |
| mistral-nemo-12b | test-v4 | RULE | 89 | 56 | 76 | 0 | 1 | 0 |
| mistral-nemo-12b | test-v4 | NEUTRAL | 113 | 35 | 52 | 0 | 0 | 0 |
| mistral-nemo-12b | test-v4 | NO-ORDER | 132 | 8 | 17 | 39 | 30 | 0 |
| mistral-nemo-12b | test-v4 | IRRELEVANT | 137 | 8 | 20 | 0 | 0 | 0 |
| mistral-nemo-12b | real-v2 | F | 12 | 9 | 15 | 0 | 0 | 0 |
| mistral-nemo-12b | real-v2 | F+S | 6 | 18 | 25 | 28 | 23 | 0 |
| mistral-nemo-12b | real-v2 | FIELDS | 12 | 9 | 15 | 2 | 0 | 0 |
| mistral-nemo-12b | real-v2 | RULE | 6 | 18 | 25 | 0 | 1 | 0 |
| mistral-nemo-12b | real-v2 | NEUTRAL | 8 | 16 | 24 | 0 | 1 | 0 |
| mistral-nemo-12b | real-v2 | NO-ORDER | 12 | 12 | 17 | 27 | 24 | 0 |
| mistral-nemo-12b | real-v2 | IRRELEVANT | 10 | 10 | 17 | 0 | 1 | 0 |

## Temperature 0.7, seeds 1-5: mean (min-max)

| Model | Set | Condition | Runs | Read (clear) | Invented order (clear) | False stops | Correct stops |
|---|---|---|---|---|---|---|---|
| qwen3-8b | test-v4 | F | 5 | 120.0 (112-129) | 29.8 (20-39) | 0.0 (0-0) | 1.4 (0-4) |
| qwen3-8b | test-v4 | F+S | 5 | 86.0 (79-102) | 64.8 (50-71) | 0.2 (0-1) | 15.4 (14-17) |
| qwen3-8b | test-v4 | NEUTRAL | 5 | 64.4 (62-68) | 84.0 (81-87) | 0.6 (0-2) | 3.4 (2-7) |
| qwen3-8b | test-v4 | IRRELEVANT | 5 | 111.2 (102-117) | 38.4 (31-50) | 0.0 (0-0) | 0.0 (0-0) |
| qwen3-8b | test-v4 | NO-ORDER | 5 | 71.0 (58-93) | 80.6 (59-93) | 0.2 (0-1) | 13.2 (13-14) |
| qwen3-8b | real-v2 | F | 5 | 7.2 (6-8) | 12.6 (10-14) | 0.2 (0-1) | 6.2 (5-8) |
| qwen3-8b | real-v2 | F+S | 5 | 7.8 (6-9) | 16.8 (15-20) | 9.0 (8-11) | 14.4 (12-16) |
| qwen3-8b | real-v2 | NEUTRAL | 5 | 5.2 (4-7) | 18.4 (17-19) | 0.4 (0-2) | 5.6 (4-8) |
| qwen3-8b | real-v2 | IRRELEVANT | 5 | 6.2 (5-8) | 14.6 (12-16) | 0.0 (0-0) | 0.4 (0-1) |
| qwen3-8b | real-v2 | NO-ORDER | 5 | 6.4 (5-7) | 19.6 (19-21) | 5.6 (4-7) | 15.2 (13-17) |
| mistral-nemo-12b | test-v4 | F | 5 | 98.6 (82-115) | 41.6 (30-57) | 0.0 (0-0) | 0.0 (0-0) |
| mistral-nemo-12b | test-v4 | F+S | 5 | 88.8 (43-107) | 47.8 (29-78) | 41.4 (27-59) | 30.0 (28-33) |
| mistral-nemo-12b | test-v4 | NEUTRAL | 5 | 89.0 (55-111) | 50.4 (33-72) | 0.0 (0-0) | 0.0 (0-0) |
| mistral-nemo-12b | test-v4 | IRRELEVANT | 5 | 119.4 (109-128) | 17.8 (11-26) | 0.0 (0-0) | 0.0 (0-0) |
| mistral-nemo-12b | test-v4 | NO-ORDER | 5 | 108.4 (61-130) | 17.2 (6-29) | 48.4 (23-74) | 29.0 (27-30) |
| mistral-nemo-12b | real-v2 | F | 5 | 12.0 (9-14) | 10.8 (9-15) | 0.0 (0-0) | 0.8 (0-2) |
| mistral-nemo-12b | real-v2 | F+S | 5 | 8.2 (3-11) | 15.6 (14-21) | 27.6 (24-29) | 23.4 (21-25) |
| mistral-nemo-12b | real-v2 | NEUTRAL | 5 | 8.0 (5-10) | 16.4 (12-21) | 0.0 (0-0) | 0.6 (0-1) |
| mistral-nemo-12b | real-v2 | IRRELEVANT | 5 | 9.4 (6-12) | 11.6 (7-16) | 0.0 (0-0) | 1.0 (1-1) |
| mistral-nemo-12b | real-v2 | NO-ORDER | 5 | 12.6 (10-17) | 10.0 (7-14) | 26.2 (24-28) | 23.0 (19-25) |
