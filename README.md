# Verified but Unasked: code and synthetic data

Code, synthetic requests, the shop world snapshot and the model outputs on the synthetic sets for the manuscript
"Verified but Unasked: Separating Reading, Stopping, and Repair in LLM-Assisted Multi-Service Scheduling"
(under preparation).

The synthetic requests were produced by `gemini-3.1-flash-lite`. The hosted systems use
`gemini-3.5-flash-lite`; the local runs use Qwen3 8B and Mistral NeMo 12B through llama.cpp.

## Layout

| Path | Contents |
|---|---|
| `code/builder`, `code/engine`, `code/evaluation`, `code/common` | data construction, scheduling engine, evaluation |
| `code/data/option_a` | synthetic dev and test requests, gold references and case packs |
| `code/data/snapshot` | shop world snapshots and their source files |
| `code/results` | outputs of the synthetic-set runs used in the manuscript |
| `code/tests`, `sota_fusion/tests` | unit tests |
| `sota_fusion` | Formalizer systems, local-model runs, analyses and their results |
| `paper_numbers/figures` | scripts and numbers behind the manuscript's tables and figures |

## System names

| Name in code | Name in manuscript |
|---|---|
| A2 | Grammar |
| A4 | Hybrid |
| B | Formalizer |
| B-ask | Formalizer+Stop |
| A3I-0 | LLM-only |

## Using the files

`predictions.jsonl` files are stored compressed. Run `gunzip` on `predictions.jsonl.gz` before using a script
that reads them. Absolute paths and account details in recorded outputs were replaced with placeholders.

## What is not included

* The 55 human-written requests and the model outputs on them are not released, because there is no record of
  consent to release them. Per-request entries for that set were removed from mixed result files; aggregate
  counts remain. Scripts that need them cannot run completely here, for example
  `paper_numbers/figures/compute_numbers.py`, `sota_fusion/run.py`, `sota_fusion/robustness.py` and anything
  that loads the `real` or `real-v2` packs. `code/builder/build_real_user_pack.py` is left out too, so
  `code/builder/build_unleaked_packs.py` and its test do not import. Some tests fail for the same reason.
* The demo web application is not included. Only its world loader (`code/server/world.py`), which the repair
  scripts import, is kept.
* The TomTom travel-time matrix is not included. With your own `TOMTOM_API_KEY`, run this from `code/`:
  `python -m builder.tomtom_matrix --fetch`. Values fetched again may differ. The SHA-256 of the matrix used in
  the manuscript is `63a8a4f0b89f44c01b5770556cfd606dd35ede42bca1e6f7ec98759463733875`.

## Data notes

Shop names, addresses and coordinates are public facts. Ratings, time slots and most prices are generated.

Internal source labels in the snapshot files and in some code comments were renamed for this release, so these
file hashes differ from the ones recorded inside the case packs and run manifests:

| File | Recorded SHA-256 | Released SHA-256 |
|---|---|---|
| `code/data/snapshot/world_2025_07_15.json` | `68a4e1abe20ffda57057ddb4cde2ff957876ce53077bf3f06ccc7e2f17c36ac5` | `b35fda89ddba2cfc4e67850777401e7dd272bfd414cd6a88dc558c5a69f90d99` |
| `code/data/snapshot/world_2025_07_15_real14d.json` | `e1469585b31e6730e9af5b9ad2cc933b279edcd4cbf13f1666f4f04f73b29075` | `174f764569d4460d819d0b43d57c9265efe186daa1a3a6e6e229f96508241df7` |

## License

The code and the synthetic data are released under the MIT License (see `LICENSE`).
