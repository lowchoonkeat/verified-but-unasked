"""Cases of REPAIR_HARD_PLAN.md: structured intents that need exactly 2 or 3 changes.

    python repair_hard_cases.py

Every intent is drawn at random (no construction from a feasible plan) and kept only by the rules
of the plan. Group 1 is the 30 infeasible synthetic cases of the main study. No model is called.
The output has no time stamp: a rerun writes the same bytes.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np

import sfcommon
from sfcommon import RESULTS

import repair
import smt_core
from common.paths import SNAPSHOT_14D
from server.world import CATEGORIES, load_world

SEED = 20261223
PER_GROUP = 30
SET_CAP = 10
MAX_DRAWS = 200_000
OUT = RESULTS / "repair_hard"
WORKERS = min(8, max(1, (os.cpu_count() or 2) - 2))
CHUNK = 256  # draws evaluated together; results are read in draw order, so it cannot change the output
CLOCK = "2025-07-15T09:00:00+08:00"
DATES = ("2025-07-16", "2025-07-17", "2025-07-18")
# Ranges, in minutes from midnight / RM / km. Budget and distance stay inside the values of the
# synthetic test set of the main study.
START_RANGE = (8 * 60 + 30, 20 * 60)      # half-hour steps
LENGTH_RANGE = (60, 6 * 60)               # half-hour steps
LATEST_END = 21 * 60
BUDGET_RANGE = (47, 242)                  # whole RM
DISTANCE_TENTHS = (5, 94)                 # 0.5 to 9.4 km, 0.1 steps
P_OPTIONAL = 0.5                          # order, budget, distance: each independently


def _hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def draw(rng: random.Random) -> dict:
    """One random intent, with the key order of sfcommon.engine_intent."""
    services = rng.sample(list(CATEGORIES), rng.choice((2, 3)))
    day = rng.choice(DATES)
    while True:
        start = rng.randrange(START_RANGE[0], START_RANGE[1] + 1, 30)
        end = start + rng.randrange(LENGTH_RANGE[0], LENGTH_RANGE[1] + 1, 30)
        if end <= LATEST_END:
            break
    order = rng.sample(services, len(services)) if rng.random() < P_OPTIONAL else None
    budget = rng.randint(*BUDGET_RANGE) if rng.random() < P_OPTIONAL else None
    distance = rng.randint(*DISTANCE_TENTHS) / 10 if rng.random() < P_OPTIONAL else None
    return {"services": services, "date": day, "time": {"start": _hhmm(start), "end": _hhmm(end)},
            "order": order, "budget": budget, "distance": distance}


def case_row(case_id: str, group: int, intent: dict, exact: dict, **extra) -> dict:
    best = exact["best"]
    return {"case_id": case_id, "group": group, "clock": CLOCK, "intent": intent,
            "min_changes": len(best["changed"]), "exact_changed": best["changed"],
            "exact_cost": best["cost"], **extra}


@lru_cache(maxsize=None)
def grid(services: tuple, day: str) -> dict | None:
    """Every plan of these services on this date that keeps the fixed rules (overlap, travel), as arrays."""
    intent = {"services": list(services), "date": day}
    pool = repair.world_pool(intent, CLOCK)
    matrix = load_world().travel_matrix
    rows = [r for r in repair._plans(intent, pool, matrix)]
    if not rows:
        return None
    col = {name: i for i, name in enumerate(sorted(pool))}
    iv = np.array([[smt_core.slot_interval(a, day) for a in r[0]] for r in rows], dtype=float)
    return {"col": col, "start": iv[:, :, 0], "end": iv[:, :, 1],
            "lo": np.array([r[1] for r in rows], dtype=float), "hi": np.array([r[2] for r in rows], dtype=float),
            "sen": np.array([r[3] for r in rows], dtype=np.int64), "km": np.array([r[4] for r in rows], dtype=float)}


def screen(intent: dict) -> tuple[str, int | None, list | None]:
    """Fast reading of what repair.repair would return: (kind, number of changes, changed set).

    The changed set is None when two sets tie on cost; repair.repair then decides. Used only to
    reject draws; every accepted case is taken from repair.repair itself.
    """
    g = grid(tuple(sorted(intent["services"])), intent["date"])
    if g is None:
        return "unrepairable", None, None
    ws, we = smt_core.window_bounds(intent)
    size = len(g["lo"])
    flags, costs = [], []

    def add(mask, cost):
        flags.append(mask)
        costs.append(np.where(mask, cost, 0.0))

    add(g["lo"] < ws - 1e-9, (ws - g["lo"]) / 60.0)
    add(g["hi"] > we + 1e-9, (g["hi"] - we) / 60.0)
    bad = np.zeros(size, dtype=bool)
    chain = intent["order"] or []
    for first, second in zip(chain, chain[1:]):
        bad |= g["start"][:, g["col"][second]] + 1e-9 < g["end"][:, g["col"][first]]
    add(bad, 1.0)
    budget, limit = intent["budget"], intent["distance"]
    if budget is None:
        add(np.zeros(size, dtype=bool), 0.0)
    else:
        add(g["sen"] > smt_core.budget_sen(budget), (g["sen"] / 100.0 - budget) / max(float(budget), 1.0))
    if limit is None:
        add(np.zeros(size, dtype=bool), 0.0)
    else:
        add(g["km"] > limit + 1e-9, (g["km"] - limit) / max(float(limit), 0.001))
    count = sum(f.astype(np.int8) for f in flags)
    least = int(count.min())
    if least == 0:
        return "pool_cap", 0, []
    at = np.flatnonzero(count == least)
    cost = sum(c[at] for c in costs)
    cheap = at[cost <= cost.min() + 1e-6]
    sets = {tuple(n for n, f in zip(smt_core.CONSTRAINT_NAMES, flags) if f[i]) for i in cheap}
    return "repair", least, list(sets.pop()) if len(sets) == 1 else None


def solve(intent: dict) -> dict:
    """kind and, for a repair, the number of changes and the changed set."""
    kind, n, changed = screen(intent)
    if kind == "repair" and n in (2, 3) and changed is None:
        changed = repair.repair(intent, CLOCK)["best"]["changed"]
    return {"kind": kind, "n": n, "changed": changed}


def stream(seed: int, max_draws: int, workers: int, seen: set):
    """(draw number, intent, solve() or None for a duplicate), in draw order."""
    rng = random.Random(seed)
    pool = ProcessPoolExecutor(workers) if workers > 1 else None
    try:
        for first in range(1, max_draws + 1, CHUNK):
            intents = [draw(rng) for _ in range(min(CHUNK, max_draws - first + 1))]
            fresh = []
            for intent in intents:
                key = json.dumps(intent)
                fresh.append(key not in seen)
                seen.add(key)
            todo = [i for i, new in zip(intents, fresh) if new]
            solved = iter(list(pool.map(solve, todo)) if pool else map(solve, todo))
            for k, (intent, new) in enumerate(zip(intents, fresh)):
                yield first + k, intent, next(solved) if new else None
    finally:
        if pool:
            pool.shutdown(cancel_futures=True)


def generate(per_group: int = PER_GROUP, set_cap: int = SET_CAP, max_draws: int = MAX_DRAWS,
             seed: int = SEED, progress: bool = False, workers: int = 1) -> tuple[list[dict], dict]:
    groups: dict[int, list[dict]] = {2: [], 3: []}
    sets: Counter = Counter()
    stats = Counter()
    filled_at = {2: None, 3: None}
    draws, started = 0, time.monotonic()
    for number, intent, exact in stream(seed, max_draws, workers, set()):
        draws = number
        if exact is None:
            stats["duplicate"] += 1
            continue
        if exact["kind"] != "repair":
            stats["feasible" if exact["kind"] == "pool_cap" else "unrepairable"] += 1
            continue
        n = exact["n"]
        if n not in groups:
            stats[f"needs_{n}"] += 1
            continue
        changed = tuple(exact["changed"]) if exact["changed"] is not None else None
        if len(groups[n]) >= per_group:
            stats[f"needs_{n}_group_full"] += 1
            continue
        if sets[changed] >= set_cap:
            stats[f"needs_{n}_set_cap"] += 1
            continue
        full = repair.repair(intent, CLOCK)
        if full["kind"] != "repair" or tuple(full["best"]["changed"]) != changed:
            raise AssertionError(f"screen and repair.repair disagree at draw {draws}: {changed} {full['best']}")
        sets[changed] += 1
        groups[n].append(case_row(f"hard{n}_{len(groups[n]) + 1:02d}", n, intent, full, draw=draws))
        if len(groups[n]) == per_group:
            filled_at[n] = draws
        if progress:
            print(f"draw {draws}: {len(groups[2])} two, {len(groups[3])} three, "
                  f"{time.monotonic() - started:.0f} s", flush=True)
        if all(len(v) >= per_group for v in groups.values()):
            break
    info = {"draws": draws, "filled_at_draw": {str(k): v for k, v in filled_at.items()},
            "reached": {str(k): len(v) for k, v in groups.items()}, "rejected": dict(sorted(stats.items()))}
    return groups[2] + groups[3], info


def one_change_cases(pack: str = "test-v4") -> list[dict]:
    """The infeasible cases of the main study (or of the dev set), in pack order."""
    rows = []
    for case, ref in sfcommon.completed_cases(pack):
        if ref.ref_best_plan_id is not None:
            continue
        intent = sfcommon.engine_intent(ref.canonical_intent)
        if case.scenario_clock_iso != CLOCK:
            raise AssertionError(f"{case.case_id}: unexpected clock {case.scenario_clock_iso}")
        exact = repair.repair(intent, CLOCK)
        rows.append(case_row(case.case_id, len(exact["best"]["changed"]), intent, exact))
    return rows


def _sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def manifest(cases: list[dict], info: dict) -> dict:
    world = load_world()
    here = sfcommon.HERE
    return {
        "seed": SEED, "per_group": PER_GROUP, "set_cap": SET_CAP, "max_draws": MAX_DRAWS, "clock": CLOCK,
        "sampling": "pure random draws filtered by the plan's rules; nothing is built from a feasible plan. "
                    "A vectorised screen rejects draws; every accepted case is computed by repair.repair",
        "ranges": {
            "services": "2 or 3 (equal chance) of " + ", ".join(CATEGORIES), "dates": list(DATES),
            "window_start": [_hhmm(v) for v in START_RANGE], "window_length_minutes": list(LENGTH_RANGE),
            "window_step_minutes": 30, "latest_end": _hhmm(LATEST_END), "budget_rm": list(BUDGET_RANGE),
            "distance_km": [v / 10 for v in DISTANCE_TENTHS], "distance_step_km": 0.1,
            "p_order_budget_distance": P_OPTIONAL, "order": "a random order of all requested services",
        },
        "generation": info,
        "changed_sets": {str(g): dict(sorted(Counter(
            "+".join(c["exact_changed"]) for c in cases if c["group"] == g).items())) for g in (1, 2, 3)},
        "services_per_case": {str(g): dict(sorted(Counter(
            str(len(c["intent"]["services"])) for c in cases if c["group"] == g).items())) for g in (1, 2, 3)},
        "plan_sha256": _sha(here / "REPAIR_HARD_PLAN.md"),
        "code_sha256": {n: _sha(here / n) for n in
                        ("repair_hard_cases.py", "repair.py", "smt_core.py", "sfcommon.py", "llm_repair.py")},
        "world": {"snapshot": SNAPSHOT_14D.name, "snapshot_sha256": _sha(SNAPSHOT_14D),
                  "dates": [world.dates[0], world.dates[-1]], "slots": len(world.records)},
    }


def dump(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(data, indent=1) + "\n").encode("utf-8"))


def main() -> None:
    new, info = generate(progress=True, workers=WORKERS)
    cases = one_change_cases() + new
    dump(OUT / "cases.json", cases)
    meta = manifest(cases, info)
    meta["cases_sha256"] = _sha(OUT / "cases.json")
    dump(OUT / "manifest.json", meta)
    print(json.dumps({k: meta[k] for k in ("generation", "changed_sets", "services_per_case", "cases_sha256")}, indent=1))


if __name__ == "__main__":
    main()
