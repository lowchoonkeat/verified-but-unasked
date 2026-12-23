# Repair when one change is not enough

Solved and minimum are counts of n cases; excess cost and proposals are means over solved cases.

| Model | Mode | Changes | n | Solved | Minimum | Excess cost | Proposals |
|---|---|---|---|---|---|---|---|
| exact (reference) | exact | 1 | 30 | 30 | 30 | 0 | n/a |
| exact (reference) | exact | 2 | 30 | 30 | 30 | 0 | n/a |
| exact (reference) | exact | 3 | 30 | 30 | 30 | 0 | n/a |
| qwen3-8b | reasons | 1 | 30 | 28 | 16 | 1.7 | 1.96 |
| qwen3-8b | reasons | 2 | 30 | 27 | 7 | 2.95 | 5.33 |
| qwen3-8b | reasons | 3 | 30 | 8 | 3 | 3.63 | 7 |
| qwen3-8b | noreason | 1 | 30 | 20 | 7 | 7.07 | 3.6 |
| qwen3-8b | noreason | 2 | 30 | 10 | 2 | 1.89 | 6.5 |
| qwen3-8b | noreason | 3 | 30 | 0 | 0 | n/a | n/a |
| mistral-nemo-12b | reasons | 1 | 30 | 24 | 12 | 0.493 | 3.58 |
| mistral-nemo-12b | reasons | 2 | 30 | 9 | 0 | 0.926 | 7.33 |
| mistral-nemo-12b | reasons | 3 | 30 | 1 | 0 | 1.65 | 10 |
| mistral-nemo-12b | noreason | 1 | 30 | 22 | 9 | 0.636 | 4.18 |
| mistral-nemo-12b | noreason | 2 | 30 | 9 | 0 | 0.942 | 7.33 |
| mistral-nemo-12b | noreason | 3 | 30 | 0 | 0 | n/a | n/a |

## Primary tests (60 new cases, reasons against no reasons, exact McNemar, Holm over 4)

| Model | Test | Reasons | No reasons | b | c | p | Holm p |
|---|---|---|---|---|---|---|---|
| qwen3-8b | R1 | 35 | 10 | 25 | 0 | 5.96e-08 | 2.38e-07 |
| qwen3-8b | R2 | 10 | 2 | 8 | 0 | 0.00781 | 0.0234 |
| mistral-nemo-12b | R1 | 10 | 9 | 6 | 5 | 1 | 1 |
| mistral-nemo-12b | R2 | 0 | 0 | 0 | 0 | 1 | 1 |
