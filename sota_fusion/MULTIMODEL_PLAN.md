# Multi-model replication: analysis plan

Written 2026-12-23 00:12 +0800, before any local model produced any output. The hypotheses come from
results already seen with gemini-3.5-flash-lite on the same cases. This is a replication with new
models on old data. It is not a test on unseen data.

## Setup
- Models: Qwen3-8B Q4_K_M (thinking disabled); Mistral-Nemo-Instruct-2407 Q4_K_M. Run locally with llama.cpp b13605.
- Conditions: Formalizer (B) and Formalizer+Stop (B-ask). SYSTEM text, user prompt, fields and field order are imported
  unchanged from llm_formaliser.py and llm_formaliser_ask.py. Output is constrained to the same JSON schema.
  max 2048 output tokens. No prompt tuning for any model.
- Data: test-v4 (164 clear, 36 unclear) and real-v2 (30 clear, 25 unclear). dev-v4 is only for checking that the plumbing works.
- Scoring: the repository scorer, unchanged. Unreadable or invalid output is a technical failure: not correct and not a stop.
  A case is never rerun because its answer is wrong. Only transport errors (server not reachable, timeout) are retried.

## Primary analysis: temperature 0, one run
For each model and set, F+S against F on the same cases, exact two-sided McNemar:
- H1: more correct stops on unclear requests.
- H2: more false stops on clear requests.
- H3: fewer correct answers on clear requests.
Holm correction over these 12 tests (2 models x 2 sets x 3). Alpha 0.05.
For each model and set: "replicated" if H1 and H2 both hold in the stated direction with adjusted p < 0.05;
"same direction" if both have the stated direction but not both are significant; otherwise "not replicated".
All outcomes are reported, whatever they are.

## Secondary analysis: temperature 0.7, seeds 1 to 5
Per model, set and condition: mean, minimum and maximum over the five runs of correct answers, false stops and correct stops.
Descriptive only, no tests.

## Not covered
Hybrid with other fallback models, LLM-only with other models, new human-written requests, a second annotator.
If time runs out, the order of work is: temperature 0 (both models, both sets), then seeds on real-v2, then seeds on test-v4.
Missing runs are reported as missing.

## Deviations
- 2026-12-23 00:18, after Qwen3-8B ran on dev-v4 only (Formalizer 27/34 correct, 0 false stops, 0/6 correct stops;
  Formalizer+Stop 15/34, 0, 1/6) and before any run on test-v4 or real-v2: transport errors also include HTTP 5xx;
  JSON without a required field counts as invalid; Holm always uses m = 12, also if a test is missing.
  Nothing in the prompts, models, hypotheses or tests was changed.
