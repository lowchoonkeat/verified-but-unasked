# Multi-model replication

## Primary: temperature 0, F+S against F

| Model | Set | H | F+S | F | Only F+S | Only F | p | p (Holm, m=12) | Direction |
|---|---|---|---|---|---|---|---|---|---|
| qwen3-8b | test-v4 | H1 | 16/36 | 2/36 | 14 | 0 | 0.0001221 | 0.0007324 | as stated |
| qwen3-8b | test-v4 | H2 | 0/164 | 0/164 | 0 | 0 | 1 | 1 | not as stated |
| qwen3-8b | test-v4 | H3 | 78/164 | 120/164 | 2 | 44 | 3.075e-11 | 3.69e-10 | as stated |
| qwen3-8b | real-v2 | H1 | 12/25 | 5/25 | 8 | 1 | 0.03906 | 0.1172 | as stated |
| qwen3-8b | real-v2 | H2 | 7/30 | 0/30 | 7 | 0 | 0.01562 | 0.0625 | as stated |
| qwen3-8b | real-v2 | H3 | 5/30 | 8/30 | 1 | 4 | 0.375 | 0.75 | as stated |
| mistral-nemo-12b | test-v4 | H1 | 30/36 | 0/36 | 30 | 0 | 1.863e-09 | 2.049e-08 | as stated |
| mistral-nemo-12b | test-v4 | H2 | 25/164 | 0/164 | 25 | 0 | 5.96e-08 | 4.768e-07 | as stated |
| mistral-nemo-12b | test-v4 | H3 | 70/164 | 108/164 | 4 | 42 | 5.1e-09 | 5.1e-08 | as stated |
| mistral-nemo-12b | real-v2 | H1 | 23/25 | 0/25 | 23 | 0 | 2.384e-07 | 1.669e-06 | as stated |
| mistral-nemo-12b | real-v2 | H2 | 28/30 | 0/30 | 28 | 0 | 7.451e-09 | 6.706e-08 | as stated |
| mistral-nemo-12b | real-v2 | H3 | 0/30 | 12/30 | 0 | 12 | 0.0004883 | 0.002441 | as stated |

| Model | Set | Verdict |
|---|---|---|
| qwen3-8b | test-v4 | not replicated |
| qwen3-8b | real-v2 | same direction |
| mistral-nemo-12b | test-v4 | replicated |
| mistral-nemo-12b | real-v2 | replicated |

## Secondary: temperature 0.7, seeds 1 to 5 (mean [min, max])

| Model | Set | Condition | Runs | Correct | False stops | Correct stops |
|---|---|---|---|---|---|---|
| qwen3-8b | test-v4 | B | 5/5 | 120.0 [112, 129] | 0.0 [0, 0] | 1.4 [0, 4] |
| qwen3-8b | test-v4 | B-ask | 5/5 | 86.0 [79, 102] | 0.2 [0, 1] | 15.4 [14, 17] |
| qwen3-8b | real-v2 | B | 5/5 | 7.2 [6, 8] | 0.2 [0, 1] | 6.2 [5, 8] |
| qwen3-8b | real-v2 | B-ask | 5/5 | 5.6 [4, 7] | 9.0 [8, 11] | 14.4 [12, 16] |
| mistral-nemo-12b | test-v4 | B | 5/5 | 98.6 [82, 115] | 0.0 [0, 0] | 0.0 [0, 0] |
| mistral-nemo-12b | test-v4 | B-ask | 5/5 | 69.2 [39, 88] | 41.4 [27, 59] | 30.0 [28, 33] |
| mistral-nemo-12b | real-v2 | B | 5/5 | 12.0 [9, 14] | 0.0 [0, 0] | 0.8 [0, 2] |
| mistral-nemo-12b | real-v2 | B-ask | 5/5 | 0.6 [0, 2] | 27.6 [24, 29] | 23.4 [21, 25] |
