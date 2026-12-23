"""Deterministic A+B repair (no LLM): exact minimal relaxation over the world's slots.

Universe: every world slot of the requested services on the requested date (server.world), minus
slots starting before the scenario clock, with a stated shop filter applied. services, date, shop,
overlap and travel are never relaxed. Relaxable: time_start earlier, time_end later, budget up,
distance up, order dropped. A repair is a PROPOSAL that the customer must confirm; it is never a
selected_plan_id.
"""

from __future__ import annotations

from datetime import datetime
from functools import lru_cache
from typing import Any, Iterable, Mapping

import sfcommon
import smt_core
from engine.scheduler import _EPS, _lookup_travel, classify_plan, make_plan_id
from engine.snapshot import _fits_window
from server.world import load_world


def world_pool(intent: Mapping[str, Any], clock_iso: str) -> dict[str, list]:
    world = load_world()
    clock = datetime.fromisoformat(clock_iso)
    pool = smt_core.build_pool(intent, list(world.records.values()), world.shop_catalogue)
    return {s: [a for a in items if datetime.fromisoformat(str(a["start"])) >= clock] for s, items in pool.items()}


def _plans(intent, pool, matrix) -> Iterable[tuple]:
    """Every plan of the pool that satisfies the hard background (overlap, time-ordered travel).

    Yields (slots by sorted service, min_start, max_end, sen, max_km, order_violated).
    """
    day = str(intent.get("date") or "")[:10]
    services = sorted(pool)
    if not services or any(not pool[s] for s in services):
        return
    info = []
    for s in services:
        rows = []
        for a in pool[s]:
            s0, s1 = smt_core.slot_interval(a, day)
            rows.append((s0, s1, str(a["slot_id"]), str(a["vendor_id"]), int(round(float(a["price"]) * 100)),
                         float(a["distance_from_kl_km"]), a))
        info.append(rows)
    keys = {s.strip().lower(): i for i, s in enumerate(services)}
    chain = sfcommon.clean_order(intent.get("order"), intent.get("services")) or []
    edges = [(keys[p.strip().lower()], keys[q.strip().lower()]) for p, q in zip(chain, chain[1:])]

    @lru_cache(maxsize=None)
    def travel(a, b):
        return _lookup_travel(a, b, matrix)[0]

    def walk(i, chosen):
        if i == len(info):
            seq = sorted(chosen, key=lambda r: r[:3])
            for a, b in zip(seq, seq[1:]):
                if b[0] - a[1] + _EPS < travel(a[3], b[3]):
                    return
            yield (tuple(r[6] for r in chosen), seq[0][0], max(r[1] for r in chosen),
                   sum(r[4] for r in chosen), max(r[5] for r in chosen),
                   any(chosen[q][0] + _EPS < chosen[p][1] for p, q in edges))
            return
        for row in info[i]:
            if any(row[0] + _EPS < c[1] and c[0] + _EPS < row[1] for c in chosen):
                continue
            yield from walk(i + 1, (*chosen, row))

    yield from walk(0, ())


def _clock_text(minutes: float) -> str:
    m = int(round(minutes))
    if m > 1440:
        m -= 1440
    return f"{m // 60:02d}:{m % 60:02d}"


def intent_changes(intent: Mapping[str, Any], relaxed: Mapping[str, Any]) -> dict[str, Any]:
    """Which constraints differ between two intents, the amounts, and the normalised cost."""
    (s0, e0), (s1, e1) = smt_core.window_bounds(intent), smt_core.window_bounds(relaxed)
    changed, amounts, cost = [], {}, 0.0
    if s0 is not None and (s1 is None or s1 < s0):
        d = s0 - (s1 or 0.0)
        changed.append("time_start"); amounts["time_start_minutes"] = d; cost += d / 60.0
    if e0 is not None and (e1 is None or e1 > e0):
        d = (e1 if e1 is not None else 2880.0) - e0
        changed.append("time_end"); amounts["time_end_minutes"] = d; cost += d / 60.0
    if "order" in smt_core.stated_constraints(intent) and "order" not in smt_core.stated_constraints(relaxed):
        changed.append("order"); cost += 1.0
    for name, floor in (("budget", 1.0), ("distance", 0.001)):
        old, new = intent.get(name), relaxed.get(name)
        if old is not None and (new is None or float(new) > float(old) + _EPS):
            d = float("inf") if new is None else float(new) - float(old)
            changed.append(name); amounts[f"{name}_increase"] = round(d, 6); cost += d / max(float(old), floor)
    order = [n for n in smt_core.CONSTRAINT_NAMES if n in changed]
    return {"changed": order, "amounts": amounts, "cost": round(cost, 9)}


def _needed(intent, bounds, row) -> tuple[tuple[str, ...], float]:
    """Minimal change each constraint needs for this plan: (changed names, cost)."""
    _, lo, hi, sen, km, order_bad = row
    ws, we = bounds
    changed, cost = [], 0.0
    if ws is not None and lo < ws - 1e-9:
        changed.append("time_start"); cost += (ws - lo) / 60.0
    if we is not None and hi > we + 1e-9:
        changed.append("time_end"); cost += (hi - we) / 60.0
    if order_bad:
        changed.append("order"); cost += 1.0
    if intent.get("budget") is not None and sen > smt_core.budget_sen(intent["budget"]):
        budget = float(intent["budget"])
        changed.append("budget"); cost += (sen / 100.0 - budget) / max(budget, 1.0)
    if intent.get("distance") is not None and km > float(intent["distance"]) + _EPS:
        limit = float(intent["distance"])
        changed.append("distance"); cost += (km - limit) / max(limit, 0.001)
    return tuple(changed), round(cost, 9)


def relaxed_intent(intent, row, changed) -> dict[str, Any] | None:
    """The intent with exactly the changes this plan needs; None if 'HH:MM' cannot express it."""
    _, lo, hi, sen, km, _ = row
    out = dict(intent)
    ws, we = smt_core.window_bounds(intent)
    if "time_start" in changed or "time_end" in changed:
        window = dict(intent["time"])
        if "time_start" in changed:
            window.pop("after", None)
            window["start"] = _clock_text(lo)
        if "time_end" in changed:
            window.pop("before", None)
            window["end"] = _clock_text(hi)
        out["time"] = window
        expected = (lo if "time_start" in changed else ws, hi if "time_end" in changed else we)
        if smt_core.window_bounds(out) != expected:
            return None
    if "order" in changed:
        out["order"] = None
    if "budget" in changed:
        out["budget"] = sen / 100.0
    if "distance" in changed:
        out["distance"] = km
    return out


def classify(intent, plan, matrix):
    """(PlanEvaluation, feasible) under the engine's classifier and snapshot time window."""
    ev = classify_plan(plan, intent, matrix)
    day = str(intent.get("date") or "")[:10]
    return ev, ev.is_feasible and all(_fits_window(a, intent.get("time"), day) for a in plan)


def _rank(ev):
    return (-round(ev.utility, 12), ev.tie_breaker[0], ev.tie_breaker[1], ev.tie_breaker[2])


def best_feasible(intent, pool, matrix):
    """Engine-utility best plan of the pool under this intent, or None."""
    bounds = smt_core.window_bounds(intent)
    best = None
    for row in _plans(intent, pool, matrix):
        if _needed(intent, bounds, row)[0]:
            continue
        ev, ok = classify(intent, row[0], matrix)
        if not ok:
            raise AssertionError(f"enumerator and classifier disagree on {ev.plan_id}: {ev.violations}")
        if best is None or _rank(ev) < _rank(best[0]):
            best = (ev, row[0])
    return best


def certify(relaxed, plan, pool, matrix) -> bool:
    """Independent re-check: Z3 satisfiable, the given plan Z3-feasible and engine-feasible."""
    case = smt_core.SmtCase(relaxed, pool, matrix)
    return case.check()[0] and case.plan_feasible(plan) and classify(relaxed, plan, matrix)[1]


def repair(intent: Mapping[str, Any], clock_iso: str, *, pinned: Iterable[str] = (), pool=None,
           matrix=None) -> dict[str, Any]:
    """Exact enumeration. kind: 'pool_cap' | 'repair' | 'unrepairable'."""
    matrix = matrix if matrix is not None else load_world().travel_matrix
    pool = pool if pool is not None else world_pool(intent, clock_iso)
    pinned = set(pinned)
    bounds = smt_core.window_bounds(intent)
    stated = smt_core.stated_constraints(intent)
    ties: dict[tuple, tuple[float, list]] = {}  # changed set -> (min cost, rows at that cost)
    n_plans = unrepresentable = 0
    for row in _plans(intent, pool, matrix):
        n_plans += 1
        changed, cost = _needed(intent, bounds, row)
        if pinned & set(changed):
            continue
        current = ties.get(changed)
        if current is not None and cost > current[0]:
            continue
        if changed and relaxed_intent(intent, row, changed) is None:
            unrepresentable += 1
            continue
        if current is None or cost < current[0]:
            ties[changed] = (cost, [row])
        else:
            current[1].append(row)

    def proposal(changed, cost, rows):
        scored = []
        for row in rows:
            relaxed = relaxed_intent(intent, row, changed)
            ev, ok = classify(relaxed, row[0], matrix)
            if not ok:
                raise AssertionError(f"repair not engine-feasible: {ev.plan_id} {ev.violations}")
            scored.append((_rank(ev), ev, relaxed, row[0]))
        _, ev, relaxed, plan = min(scored, key=lambda item: item[0])
        detail = intent_changes(intent, relaxed)
        if detail["changed"] != list(changed) or abs(detail["cost"] - cost) > 1e-6:
            raise AssertionError(f"change accounting mismatch: {detail} vs {changed} {cost}")
        return {"changed": list(changed), "amounts": detail["amounts"], "cost": cost, "relaxed_intent": relaxed,
                "proposed_plan_id": make_plan_id(plan), "utility": ev.utility, "requires_confirmation": True,
                "certified": certify(relaxed, plan, pool, matrix)}

    base = {"stated": stated, "pinned": sorted(pinned), "pool_sizes": {s: len(v) for s, v in pool.items()},
            "background_feasible_plans": n_plans, "unrepresentable_plans": unrepresentable}
    if () in ties:
        best = proposal((), *ties[()])
        return {**base, "kind": "pool_cap", "best": best, "menu": {}}
    menu = {"+".join(changed): proposal(changed, *value) for changed, value in sorted(ties.items())}
    if not menu:
        return {**base, "kind": "unrepairable", "best": None, "menu": {}}
    best = min(menu.values(), key=lambda p: (len(p["changed"]), p["cost"], -round(p["utility"], 12),
                                             p["proposed_plan_id"]))
    return {**base, "kind": "repair", "best": best, "menu": menu}
