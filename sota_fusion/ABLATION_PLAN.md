# What lowers reading when the stop rule is added? Ablation plan

Written 2026-12-23 02:08 +0800, after the results of MULTIMODEL_PLAN.md were seen and after an external review of the
draft asked to separate the stop rule from the added output fields. No ablation output existed at this time.
Same models, files, server settings, data, scorer and rules for invalid output as MULTIMODEL_PLAN.md.

## Outcome
Reading: exact match between the extracted intent and the reference intent on clear requests, scored with the repository's
score_intent, whether or not the model also stopped. (In the earlier analysis a stopped request had no scored intent.)
Also counted: requests where the model states a visit order and the reference has none (invented order).

## Conditions
- F: Formalizer prompt, Formalizer fields. F+S: stop rule in the prompt, two more fields. Both reuse the finished runs.
- FIELDS: Formalizer prompt, F+S fields. RULE: F+S prompt, Formalizer fields.
  The added fields come last in the output and the schema is only enforced while decoding, so we expect the intent of FIELDS to
  equal that of F, and the intent of RULE to equal that of F+S, for nearly every case. This is a check, not a hypothesis test.
- NEUTRAL: Formalizer prompt plus other text from the same LLM-only prompt that has nothing to do with stopping or with reading a
  request (the ranking section, repeated or cut at a line end to come within 10% of the length of the stop rule in characters).
  Formalizer fields. It controls for a longer prompt.
- NO-ORDER: F+S with only the clause on contradictory service order removed from the stop rule. The clause names visit order,
  and invented orders were the main new error of Qwen3.

## Primary tests: temperature 0
Exact two-sided McNemar on reading, clear requests, for each model and set:
- A1: F+S against NEUTRAL. If F+S reads worse, the loss is not explained by a longer prompt alone.
- A2: F+S against NO-ORDER. If F+S reads worse, the order clause contributes to the loss.
Holm over these 8 tests, alpha 0.05. NEUTRAL against F is reported without a claim.

## Secondary
NEUTRAL and NO-ORDER at temperature 0.7, seeds 1 to 5: mean, minimum, maximum. Descriptive only.

## Order of work if time runs out
Temperature 0 for both models, then seeds on real-v2, then seeds on test-v4. All outcomes are reported.

## Deviations
- 2026-12-23 02:15, after Qwen3-8B ran on dev-v4 only and before any ablation run on test-v4 or real-v2. On dev-v4 (34 clear)
  Qwen read F 27, F+S 15, NEUTRAL 12, NO-ORDER 13. The text of NEUTRAL turned out to be a poor control: the ranking section
  speaks of the visit sequence, so it could itself prompt the model to state an order. We add a fifth condition:
  IRRELEVANT: Formalizer prompt plus a text about an office building, written for this experiment, with the length of the stop
  rule within 10% and no words on requests, dates, order or stopping. Formalizer fields.
  New primary test A3: F+S against IRRELEVANT. If F+S does not read worse, the loss is explained by added text of any kind.
  Holm now over 12 tests. IRRELEVANT also runs with seeds 1 to 5. All planned tests stay and are reported.
