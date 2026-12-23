# Hybrid with typed values: a supplementary run

Written 2026-12-23 08:51 +08:00, after the planned Hybrid run of Qwen3-8B on test-v4 and real-v2 had been seen and before any output of
this variant. Post hoc and exploratory. It does not replace the planned run, and the primary tests of LOCAL_SYSTEMS_PLAN.md stay on
the planned run.

## Reason
In the planned run Qwen3 gave exactly the counts of the grammar on both sets. Most of its proposals were rejected because value_json
must be a JSON value encoded inside a string, and the model wrote the bare value. The planned run therefore measures this encoding
more than the reading of the request.

## Change
Only the decoding schema of value_json changes. The model writes the value itself, with the type that the repo's prompt gives for the
field (services and order: list of the six service names; date: YYYY-MM-DD; time: object with start, end or both, HH:MM; budget and
distance: number). The client encodes it as the string that the repo's code expects. Prompt, quote check, retry, merging with the grammar
and scoring stay unchanged. Both models, test-v4 and real-v2, temperature 0, seed 0, one run. A trial on dev-v4 may fix only
faults of the connection.

## Report
Counts next to the planned run, the grammar and Formalizer+Stop, and the number of accepted proposals. Exact McNemar tests against
the grammar alone (correct answers, false stops, correct stops) with uncorrected p-values, labelled exploratory. Reported whatever
the outcome. The hosted model had no such help, so its Hybrid is not compared by a test.
