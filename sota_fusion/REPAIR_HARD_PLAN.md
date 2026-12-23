# Repair when one change is not enough: plan

Written 2026-12-23 05:10 +0800, after all earlier repair results had been seen. No case of the new set and no local-model repair
output existed at this time. Reason: in all 30 infeasible synthetic cases of the main study, one change is enough.

## Cases
A seeded program (seed 20261223) builds structured intents over the same booking world. There is no request text, so reading is not
involved. Draw 2 or 3 services, one of the three dates, a window, and optionally an order, a budget and a distance limit, all at
random, then keep an intent only if it has no feasible plan and the exact repair (repair.repair, accepting customer) needs exactly
2 changes (30 cases) or exactly 3 (30 cases). At most 10 cases of a group may share the same set of changed constraints. If a group
cannot be filled in 200,000 draws, or this cap cannot be met, report the number reached; do not relax the rules by hand.
Exact minimality is confirmed by a second program that does not use repair.py: it enumerates all plans of the pool and counts the
constraints that each one violates. Any disagreement stops the work.
The original 30 cases are run too, as the one-change group.

## Methods
Exact repair; LLM-guided loop with reasons; LLM-guided loop without reasons. Loop, prompt, facts and limit of 10 proposals are those of
the main study (llm_repair.run_loop, unchanged). Models: Qwen3-8B and Mistral NeMo as in MULTIMODEL_PLAN.md, temperature 0, one run.
Accepting customer only. An unreadable answer counts as an invalid proposal.

## Outcomes
Solved within 10 proposals; solved with the minimum number of changes; and, for solved cases, excess cost and number of proposals.
Exact repair is optimal by construction and the cases are selected with it, so it is a reference and is not tested against the loop.

## Primary tests
Exact two-sided McNemar, with reasons against without, on the 60 new cases, for each model:
- R1: solved within 10 proposals.
- R2: solved with the minimum number of changes.
Holm over these 4 tests, alpha 0.05. Everything else is descriptive, by group (1, 2, 3 changes).

## Limits known now
The intents are drawn by a program and are not requests that people made. The hosted model is not run on them. The results do not show
what customers prefer. All outcomes are reported.

## Deviations
- 2026-12-23 06:06, after a trial of Qwen3-8B on the 6 infeasible development cases and before any model ran on the 60 new or
  the 30 original test cases. In the trial, 18 of 74 answers ran into the limit of 2048 tokens inside the free-text explanation and
  were lost, although the field and the value come first. The decoding schema now limits the explanation to 300 characters. Prompt,
  loop, parser and all other settings are unchanged, and the limit is the same for both models and both versions. The hosted model of
  the main study had no such limit. Cases run in 4 processes. The trial output before this change is kept in dev_before_limit/.
- 2026-12-23 06:16, still before any model ran on the new or the original test cases. A second trial on the development cases showed
  the same endless text inside new_value. That field is now limited to 20 characters, which is enough for every valid value. The
  parser is unchanged, so a value cut at 20 characters counts as invalid unless it still reads as a valid one. The second trial is
  kept in dev_before_limit2/.
- 2026-12-23 06:18, still before any model ran on the new or the original test cases. In a third trial on the development cases,
  Qwen3 kept writing numbers in a form that the parser rejects, such as ">$76.00" or ": 1.0}  // Increase", up to 10 times per case.
  Nearly all new cases involve a budget or a distance, so the study would have measured this form and not the repair. Decoding now
  accepts only a clock time, a number, or "drop" for new_value, in place of the 20-character limit. It does not restrict which
  field is chosen, how large the value is, or whether the value fits the field. The parser is unchanged. The same holds for both
  models and both versions. The hosted model had no such restriction. The third trial is kept in dev_before_limit3/.
