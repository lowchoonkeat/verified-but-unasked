"""The four extra conditions of ABLATION_PLAN.md, run with run_local's cache, manifest, resume and scoring.

    python local_server.py start --model qwen3-8b
    python run_ablation.py --model qwen3-8b --packs dev-v4
    python run_ablation.py --model qwen3-8b --packs test-v4 real-v2 --conditions NEUTRAL NO-ORDER \
        --temperature 0.7 --seeds 1 2 3 4 5

Output goes to results/local_ablation/; results/local/ is never written. The adapters are the
repo's own (Formalizer or Formalizer+Stop): a wrapper swaps in this condition's system text and
schema, so the reading and stopping logic is unchanged.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import sys
from contextlib import contextmanager
from pathlib import Path

import sfcommon

import llm_formaliser
import llm_formaliser_ask as ask
import run_local
from evaluation.LLM_only_config import A3I0_SYSTEM_PROMPT
from evaluation.scoring import ConditionPrediction
from local_client import LocalJSON, ProviderError

ABLATION_RESULTS = sfcommon.RESULTS / "local_ablation"
PLAN = sfcommon.HERE / "ABLATION_PLAN.md"
NEUTRAL_START, NEUTRAL_END = "### 3. Ranking Feasible Plans", "### 4. Output Requirements"
ORDER_CLAUSE = "the stated service order contradicts itself or cannot be chained; "


def neutral_text(target: int | None = None) -> str:
    """The ranking section of the LLM-only prompt, repeated and cut at a line end, to the length of the stop rule."""
    target = len(ask.status_rules()) if target is None else target
    start = A3I0_SYSTEM_PROMPT.index(NEUTRAL_START)
    section = A3I0_SYSTEM_PROMPT[start:A3I0_SYSTEM_PROMPT.index(NEUTRAL_END, start)].strip()
    lines = section.split("\n")
    repeated = lines * (target // len(section) + 2)
    text = min(("\n".join(repeated[:i]) for i in range(1, len(repeated) + 1)),
               key=lambda t: abs(len(t) - target))
    if abs(len(text) - target) > 0.10 * target:
        raise ValueError(f"neutral text has {len(text)} characters, the stop rule {target}: not within 10%")
    return text


# Written for this experiment: no words on requests, services, dates, times, order, sequence, limits or stopping.
IRRELEVANT_TEXT = """Background on the office building:
- The lobby has a grey stone floor and two large windows that face the garden. The walls are painted white and the ceiling is made of light wood panels.
- The kitchen on the ground floor has a coffee machine, a water filter and a shelf with cups. Staff wash their own cups and wipe the table when it is dirty.
- The meeting rooms are named after trees: Oak, Maple, Birch and Pine. Each room has a round table, a screen on the wall and a small lamp in the corner.
- The printer uses recycled paper. Spare paper is kept in the cupboard beside the stairs, together with pens, envelopes and tape.
- The garden behind the building has a wooden bench, a pond with fish and several old fruit trees. Birds often nest in the hedge near the fence.
- The roof is covered with solar panels, and rain water is collected in a tank for the plants.
- The carpet in the library is blue. The chairs are soft, and the shelves hold novels, maps and dictionaries."""


def no_order_system() -> str:
    if ask.SYSTEM.count(ORDER_CLAUSE) != 1:
        raise ValueError("the contradictory-order clause is not in the F+S system text exactly once")
    return ask.SYSTEM.replace(ORDER_CLAUSE, "")


# name -> (adapter of the repo, system text, schema)
CONDITIONS = {
    "FIELDS": (ask.AskAdapter, llm_formaliser.SYSTEM, ask.SCHEMA),
    "RULE": (llm_formaliser.FormaliserAdapter, ask.SYSTEM, llm_formaliser.SCHEMA),
    "NEUTRAL": (llm_formaliser.FormaliserAdapter, llm_formaliser.SYSTEM + "\n\n" + neutral_text(),
                llm_formaliser.SCHEMA),
    "IRRELEVANT": (llm_formaliser.FormaliserAdapter, llm_formaliser.SYSTEM + "\n\n" + IRRELEVANT_TEXT,
                   llm_formaliser.SCHEMA),
    "NO-ORDER": (ask.AskAdapter, no_order_system(), ask.SCHEMA),
}


def adapter_for(name: str):
    """A class with the interface run_local.run_one expects, around the repo adapter."""
    base, system, schema = CONDITIONS[name]

    class Adapter:
        config_id = f"abl-{name.lower()}-v1"

        def __init__(self, client) -> None:
            def swapped(_system, prompt, _schema, *, tag):
                return client(system, prompt, schema, tag={**tag, "condition": name})

            self.inner = base(swapped)
            self.checks = self.inner.checks

        def run_case(self, case_input):
            pred = self.inner.run_case(case_input)
            return ConditionPrediction.from_dict(
                {**pred.to_dict(), "condition": name, "config_id": self.config_id})

    return Adapter


@contextmanager
def patched(name: str):
    """Point run_local at this condition and at results/local_ablation/ for the length of one run."""
    saved = run_local.LOCAL_RESULTS, run_local.CONDITIONS, run_local.write_json
    system, schema = CONDITIONS[name][1], CONDITIONS[name][2]
    write = saved[2]

    def write_json(path: Path, data) -> None:
        if Path(path).name == "manifest.json":
            data = {**data, "plan_sha256": hashlib.sha256(PLAN.read_bytes()).hexdigest(),
                    "plan": PLAN.name, "system": system}
        write(path, data)

    run_local.LOCAL_RESULTS = ABLATION_RESULTS
    run_local.CONDITIONS = {name: (adapter_for(name), system, copy.deepcopy(schema))}
    run_local.write_json = write_json
    try:
        yield
    finally:
        run_local.LOCAL_RESULTS, run_local.CONDITIONS, run_local.write_json = saved


def run_one(*, condition: str, client_factory=LocalJSON, **kw) -> dict:
    with patched(condition):
        return run_local.run_one(condition=condition, client_factory=client_factory, **kw)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", choices=sorted(run_local.local_server.MODELS), required=True)
    ap.add_argument("--packs", nargs="+", choices=run_local.PACKS, required=True)
    ap.add_argument("--conditions", nargs="+", choices=list(CONDITIONS), default=list(CONDITIONS))
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--seeds", nargs="+", type=int, default=None, help="default: 0 at temperature 0")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    seeds = args.seeds if args.seeds is not None else [0]
    if args.temperature > 0 and args.seeds is None:
        sys.exit("give --seeds for a temperature above 0")
    server = run_local.current_server(args.model)
    for seed in seeds:
        for pack in args.packs:
            for condition in args.conditions:
                try:
                    s = run_one(condition=condition, model=args.model, pack=pack, temperature=args.temperature,
                                seed=seed, workers=args.workers, server=server)
                except ProviderError as exc:
                    print(f"STOPPED in {condition} {pack} seed {seed}: {exc}\nRerun the same command to resume.")
                    sys.exit(2)
                print(f"{args.model} {condition:8} {pack:8} t{args.temperature:g} s{seed}: "
                      f"correct {s['correct']}/{s['n_clear']}, false stops {s['false_stops']}, "
                      f"correct stops {s['correct_stops']}/{s['n_unclear']}, valid JSON {s['valid_json']}/{s['n']}, "
                      f"{s['seconds_per_call']['mean']} s/call, wall {s['wall_seconds_this_invocation']} s", flush=True)


if __name__ == "__main__":
    main()
