# Hybrid and LLM-only with the two open models

Written 2026-12-23 08:21 +08:00, before any local model produced output for these two systems. The results of the hosted model
and the local results of Formalizer (F) and Formalizer+Stop (F+S) had been seen. Exploratory for the article as a whole.

## Question
The replication covers only F and F+S. Do Hybrid (A4) and LLM-only (A3I-0) behave with small open models as with the hosted model?

## What runs
- Models and server: qwen3-8b and mistral-nemo-12b, same files and build as MULTIMODEL_PLAN.md, thinking off, temperature 0, seed 0, one run.
- Packs: dev-v4 (trial only), then test-v4 (164 clear, 36 unclear) and real-v2 (30 clear, 25 unclear).
- The repo's A4Adapter and A3I0Adapter run unchanged: prompts, schemas, validation, the one validation retry and the scorer. Only the
  Gemini client object is replaced by one that calls the local server, and the free-tier pacing is switched off.
- A4 fallback: JSON schema output, at most 2048 tokens, as in the repo.
- A3I-0: a forced function call with the repo's tool, so the model sees the field descriptions as the hosted model does. The input
  limit is the repo's, counted with each model's own tokenizer; the repo's rule drops the latest slots until the input fits. Output is
  at most 4096 tokens (hosted: 65536), context 16384 tokens per slot.
- An unreadable or invalid answer after the retry is a technical failure of that system, neither correct nor a stop. For A4 the
  repo falls back to the grammar alone.

## Known differences from the hosted runs
Other tokenizers, so other plans may be shown; the hosted LLM-only used medium thinking, these runs use none; the output limit.
Hybrid settles many requests by its grammar without any model call, and its grammar and prompt were revised after seeing these
requests. Its result therefore says little about the model; the number of cases with a model call is reported.

## Analysis
Primary, two-sided exact McNemar on the same cases, Holm over all 8: for each model and set, Hybrid against F+S on
(P1) correct answers on clear requests and (P2) correct stops on unclear requests.
Descriptive only: all counts of LLM-only (its input differs and it is scored on the shown plans), false stops, technical failures,
truncated cases, Hybrid against the grammar alone (what the local model adds), and the same systems with the hosted model.
A missing or incomplete cell is reported as missing. All results are reported, also if they weaken the article.

## Allowed changes after the dev trial
Only faults of the connection (transport, parsing of the tool call, context size). Prompts, schemas and limits stay. Every change is
dated below, before test-v4 or real-v2 runs.

## Deviations
- 2026-12-23 08:36, after a trial on 6 requests of dev-v4 per model and system, before any run on test-v4 or real-v2. The local server does
  not enforce the forced function call: Mistral NeMo wrote free text up to the output limit on 2 of 6 first attempts of LLM-only.
  The hosted service enforces the call. The request is now rendered with the model's own chat template, including the tool, the
  opening of the tool call is written for the model, and decoding of the arguments is constrained to the tool's schema. This holds
  for both models. Prompt, tool schema, limits, validation and retry are unchanged. The first trial is kept in dev_trial_before_forced/.
- Same time, no change made: for Hybrid the local server uses the output schema only to constrain decoding, so the models do not see
  its field descriptions; the hosted model may. The system prompt states the form of each value. In the trial no local proposal was
  accepted, so Hybrid gave the result of the grammar. This was the same for Formalizer and Formalizer+Stop in the replication.
- The hosted LLM-only results are added to the descriptive table, and shown as missing while they are incomplete.
- 2026-12-23 09:56, after the runs of Qwen3-8B and before any run of Mistral NeMo on test-v4 or real-v2. In a trial on dev-v4 the forced call of
  LLM-only for Mistral NeMo lacked the start-of-text token that the chat endpoint adds. It is now added. Qwen3-8B uses no such token,
  so its runs are the same. The trial without the token is kept in dev_trial_without_bos/.
- Same time: the runs of Mistral NeMo use a fixed Python hash seed, since the order of shop names in the Hybrid prompt depends on it.
  The planned Hybrid run of Qwen3-8B did not fix it.
