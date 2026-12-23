# Hybrid and LLM-only with local models

## Primary: Hybrid against Formalizer+Stop (exact McNemar, Holm over 8)

| Model | Set | Test | n | Hybrid | F+S | Only Hybrid | Only F+S | p | Holm p |
|---|---|---|---|---|---|---|---|---|---|
| qwen3-8b | test-v4 | P1 | 164 | 159 | 78 | 85 | 4 | 8.27e-21 | 5.79e-20 |
| qwen3-8b | test-v4 | P2 | 36 | 25 | 16 | 13 | 4 | 0.049 | 0.196 |
| mistral-nemo-12b | test-v4 | P1 | 164 | 159 | 70 | 91 | 2 | 8.83e-25 | 7.06e-24 |
| mistral-nemo-12b | test-v4 | P2 | 36 | 25 | 30 | 4 | 9 | 0.267 | 0.375 |
| qwen3-8b | real-v2 | P1 | 30 | 14 | 5 | 12 | 3 | 0.0352 | 0.176 |
| qwen3-8b | real-v2 | P2 | 25 | 18 | 12 | 9 | 3 | 0.146 | 0.375 |
| mistral-nemo-12b | real-v2 | P1 | 30 | 14 | 0 | 14 | 0 | 0.000122 | 0.000732 |
| mistral-nemo-12b | real-v2 | P2 | 25 | 18 | 23 | 1 | 6 | 0.125 | 0.375 |

## Descriptive counts (LLM-only is scored on the plans it was shown)

| Model | Set | System | Correct / clear | False stops | Correct stops / unclear | Technical failures | Truncated |
|---|---|---|---|---|---|---|---|
| qwen3-8b | test-v4 | F+S | 78/164 | 0 | 16/36 | 0 | - |
| qwen3-8b | test-v4 | A4 | 159/164 | 2 | 25/36 | 0 | 0 |
| qwen3-8b | test-v4 | A3I-0 | 0/164 | 0 | 6/36 | 34 | 123 |
| mistral-nemo-12b | test-v4 | F+S | 70/164 | 25 | 30/36 | 0 | - |
| mistral-nemo-12b | test-v4 | A4 | 159/164 | 2 | 25/36 | 0 | 0 |
| mistral-nemo-12b | test-v4 | A3I-0 | 0/164 | 0 | 2/36 | 32 | 123 |
| - | test-v4 | grammar alone (A2) | 159/164 | 2 | 25/36 | 0 | - |
| hosted | test-v4 | hosted Hybrid (A4) | 159/164 | 2 | 25/36 | 0 | - |
| hosted | test-v4 | hosted LLM-only (A3I-0) | missing (have 108/200) | missing | missing | missing | missing |
| qwen3-8b | real-v2 | F+S | 5/30 | 7 | 12/25 | 0 | - |
| qwen3-8b | real-v2 | A4 | 14/30 | 7 | 18/25 | 0 | 0 |
| qwen3-8b | real-v2 | A3I-0 | 0/30 | 0 | 2/25 | 3 | 47 |
| mistral-nemo-12b | real-v2 | F+S | 0/30 | 28 | 23/25 | 0 | - |
| mistral-nemo-12b | real-v2 | A4 | 14/30 | 7 | 18/25 | 0 | 0 |
| mistral-nemo-12b | real-v2 | A3I-0 | 0/30 | 0 | 0/25 | 15 | 47 |
| - | real-v2 | grammar alone (A2) | 14/30 | 7 | 18/25 | 0 | - |
| hosted | real-v2 | hosted Hybrid (A4) | 21/30 | 4 | 17/25 | 0 | - |
| hosted | real-v2 | hosted LLM-only (A3I-0) | 5/30 | 0 | 13/25 | 3 | 47 |

## Exploratory (post hoc): Hybrid with typed values

| Model | Set | System | Correct / clear | False stops | Correct stops / unclear | Technical failures | Accepted proposals |
|---|---|---|---|---|---|---|---|
| qwen3-8b | test-v4 | A4-typed | 157/164 | 2 | 26/36 | 0 | 205 |
| qwen3-8b | test-v4 | A4 | 159/164 | 2 | 25/36 | 0 | 9 |
| qwen3-8b | test-v4 | grammar alone (A2) | 159/164 | 2 | 25/36 | 0 | - |
| qwen3-8b | test-v4 | F+S | 78/164 | 0 | 16/36 | 0 | - |
| mistral-nemo-12b | test-v4 | A4-typed | 154/164 | 2 | 25/36 | 0 | 448 |
| mistral-nemo-12b | test-v4 | A4 | 159/164 | 2 | 25/36 | 0 | 0 |
| mistral-nemo-12b | test-v4 | grammar alone (A2) | 159/164 | 2 | 25/36 | 0 | - |
| mistral-nemo-12b | test-v4 | F+S | 70/164 | 25 | 30/36 | 0 | - |
| qwen3-8b | real-v2 | A4-typed | 16/30 | 4 | 17/25 | 0 | 60 |
| qwen3-8b | real-v2 | A4 | 14/30 | 7 | 18/25 | 0 | 0 |
| qwen3-8b | real-v2 | grammar alone (A2) | 14/30 | 7 | 18/25 | 0 | - |
| qwen3-8b | real-v2 | F+S | 5/30 | 7 | 12/25 | 0 | - |
| mistral-nemo-12b | real-v2 | A4-typed | 16/30 | 4 | 16/25 | 0 | 90 |
| mistral-nemo-12b | real-v2 | A4 | 14/30 | 7 | 18/25 | 0 | 0 |
| mistral-nemo-12b | real-v2 | grammar alone (A2) | 14/30 | 7 | 18/25 | 0 | - |
| mistral-nemo-12b | real-v2 | F+S | 0/30 | 28 | 23/25 | 0 | - |

Exploratory: A4-typed against the grammar alone, exact McNemar, p not corrected.

| Model | Set | Outcome | n | A4-typed | A2 | Only typed | Only A2 | p (uncorrected) |
|---|---|---|---|---|---|---|---|---|
| qwen3-8b | test-v4 | correct answers | 164 | 157 | 159 | 0 | 2 | 0.5 |
| qwen3-8b | test-v4 | false stops | 164 | 2 | 2 | 0 | 0 | 1 |
| qwen3-8b | test-v4 | correct stops | 36 | 26 | 25 | 1 | 0 | 1 |
| mistral-nemo-12b | test-v4 | correct answers | 164 | 154 | 159 | 0 | 5 | 0.0625 |
| mistral-nemo-12b | test-v4 | false stops | 164 | 2 | 2 | 0 | 0 | 1 |
| mistral-nemo-12b | test-v4 | correct stops | 36 | 25 | 25 | 0 | 0 | 1 |
| qwen3-8b | real-v2 | correct answers | 30 | 16 | 14 | 6 | 4 | 0.754 |
| qwen3-8b | real-v2 | false stops | 30 | 4 | 7 | 0 | 3 | 0.25 |
| qwen3-8b | real-v2 | correct stops | 25 | 17 | 18 | 0 | 1 | 1 |
| mistral-nemo-12b | real-v2 | correct answers | 30 | 16 | 14 | 8 | 6 | 0.791 |
| mistral-nemo-12b | real-v2 | false stops | 30 | 4 | 7 | 0 | 3 | 0.25 |
| mistral-nemo-12b | real-v2 | correct stops | 25 | 16 | 18 | 0 | 2 | 0.5 |
