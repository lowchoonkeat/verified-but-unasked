"""Second program for the minimal number of changes. It does not use repair.py or llm_repair.py.

    python verify_repair_hard.py

For every case of results/repair_hard/cases.json it enumerates all plans of the world slots on the
requested date and counts the constraints each plan violates. It checks that no plan violates none,
that the smallest count, the changed set and its cost agree with the case file, and that all 30
original cases need exactly one change. Any disagreement ends with exit code 1.
"""

from __future__ import annotations

import itertools
import json
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime

# Block the modules under test: any import of them, direct or indirect, fails.
sys.modules["repair"] = None
sys.modules["llm_repair"] = None

import sfcommon  # noqa: E402  (puts the repo on sys.path, read only)
from server.world import load_world  # noqa: E402

CASES = sfcommon.RESULTS / "repair_hard" / "cases.json"
ORDER = ("time_start", "time_end", "order", "budget", "distance")


def _minutes(timestamp: str, day: str) -> float:
    moment = datetime.fromisoformat(timestamp)
    days = (moment.date() - datetime.fromisoformat(day).date()).days
    return days * 1440 + moment.hour * 60 + moment.minute + moment.second / 60


def _clock(text: str) -> int:
    hours, minutes = text.split(":")[:2]
    return int(hours) * 60 + int(minutes)


def enumerate_case(intent: dict, clock: str) -> dict:
    """{'plans', 'min_changes', 'best': {changed set at that count: smallest cost}}."""
    if intent.get("shop") or not set(intent) <= {"services", "date", "time", "order", "budget", "distance"}:
        raise ValueError(f"intent has a field this verifier does not read: {sorted(intent)}")
    world = load_world()
    day, now = intent["date"], datetime.fromisoformat(clock)
    pools = []
    for service in intent["services"]:
        pools.append([(_minutes(r["start"], day), _minutes(r["end"], day), r["vendor_id"],
                       round(float(r["price"]) * 100), float(r["distance_from_kl_km"]), service)
                      for r in world.records.values()
                      if r["service"] == service and r["date"] == day and datetime.fromisoformat(r["start"]) >= now])
    window = intent.get("time") or {}
    if not set(window) <= {"start", "end"}:
        raise ValueError(f"unexpected window keys: {sorted(window)}")
    ws = _clock(window["start"]) if "start" in window else None
    we = _clock(window["end"]) if "end" in window else None
    if ws is not None and we is not None and we <= ws:
        we += 1440
    chain = intent.get("order") or []
    budget, limit = intent.get("budget"), intent.get("distance")
    matrix = world.travel_matrix
    total_plans, smallest, best = 0, None, {}
    for plan in itertools.product(*pools):
        ordered = sorted(plan, key=lambda x: (x[0], x[1]))
        possible = True
        for a, b in zip(ordered, ordered[1:]):
            need = 0.0 if a[2] == b[2] else float(matrix[a[2]][b[2]]["travel_minutes"])
            if b[0] < a[1] - 1e-9 or b[0] - a[1] + 1e-9 < need:
                possible = False
                break
        if not possible:
            continue
        total_plans += 1
        violated, cost = [], 0.0
        first, last = ordered[0][0], max(x[1] for x in plan)
        if ws is not None and first < ws - 1e-9:
            violated.append("time_start")
            cost += (ws - first) / 60
        if we is not None and last > we + 1e-9:
            violated.append("time_end")
            cost += (last - we) / 60
        if len(chain) >= 2:
            by_service = {x[5]: x for x in plan}
            if any(by_service[q][0] < by_service[p][1] - 1e-9 for p, q in zip(chain, chain[1:])):
                violated.append("order")
                cost += 1.0
        if budget is not None:
            spent = sum(x[3] for x in plan)
            if spent > math.floor(float(budget) * 100 + 1e-6):
                violated.append("budget")
                cost += (spent / 100 - float(budget)) / max(float(budget), 1.0)
        if limit is not None:
            far = max(x[4] for x in plan)
            if far > float(limit) + 1e-9:
                violated.append("distance")
                cost += (far - float(limit)) / max(float(limit), 0.001)
        if smallest is None or len(violated) < smallest:
            smallest, best = len(violated), {}
        if len(violated) == smallest:
            key = "+".join(n for n in ORDER if n in violated)
            best[key] = min(cost, best.get(key, math.inf))
    return {"plans": total_plans, "min_changes": smallest, "best": best}


def problems(case: dict, found: dict) -> list[str]:
    out = []
    if not found["plans"]:
        return ["no plan satisfies the fixed rules"]
    if found["min_changes"] == 0:
        return ["a feasible plan exists"]
    if found["min_changes"] != case["min_changes"]:
        out.append(f"minimum is {found['min_changes']}, case says {case['min_changes']}")
    if case["group"] != case["min_changes"]:
        out.append(f"group {case['group']} but {case['min_changes']} changes")
    name = "+".join(case["exact_changed"])
    if name not in found["best"]:
        out.append(f"changed set {name} is not minimal; minimal sets: {sorted(found['best'])}")
    else:
        cheapest = min(found["best"].values())
        if abs(found["best"][name] - case["exact_cost"]) > 1e-6 or abs(cheapest - case["exact_cost"]) > 1e-6:
            out.append(f"cost {case['exact_cost']}, found {found['best'][name]} (cheapest {cheapest})")
    return out


def check(case: dict) -> tuple[str, int, list[str]]:
    found = enumerate_case(case["intent"], case["clock"])
    return case["case_id"], case["group"], problems(case, found)


def main() -> None:
    if not CASES.exists():
        sys.exit(f"no case file: {CASES}")
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    with ProcessPoolExecutor(min(8, max(1, (os.cpu_count() or 2) - 2))) as pool:
        results = list(pool.map(check, cases))
    bad = {case_id: found for case_id, _, found in results if found}
    counts = {g: sum(group == g for _, group, _ in results) for g in (1, 2, 3)}
    report = {"checked": len(results), "by_group": counts, "disagreements": bad}
    (CASES.parent / "verification.json").write_bytes((json.dumps(report, indent=1) + "\n").encode("utf-8"))
    print(json.dumps(report, indent=1))
    if bad or counts[1] != 30:
        sys.exit(1)


if __name__ == "__main__":
    main()
