"""Z3 encoding of one booking case (the 'B' solver over 'A' semantics).

One finite-domain choice variable per requested service (a bit-vector indexing its slot pool).
Always-on background: no customer overlap, and travel gap >= matrix minutes between services that
are consecutive in time. User constraints are tracked assumptions named time_start, time_end,
order, budget, distance (only when stated).

Order semantics: engine.scheduler._order_slots_for_travel keeps the stated chain and otherwise
goes by start time, so a violated chain shows up there as a travel-buffer violation. When the
chain is respected the visit sequence is the time order, so 'background travel on time order' +
'order assumption: each chain predecessor ends by its successor's start' is equivalent.

All arithmetic on user quantities is decided in Python (precomputed booleans per slot / pair);
Z3 only sees integers (prices in sen) and Booleans.
"""

from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

import sfcommon  # noqa: F401  (puts the repo on sys.path)
import z3
from engine.scheduler import _EPS, _lookup_kl_distance_km, _lookup_travel, _parse_minutes, _vendor_id
from engine.snapshot import (_extract_windows, _minutes_from_day_start, _resolve_allowed_vendor_ids,
                             _slot_date, _slot_matches_shop, _time_of_day_minutes, slot_sort_key)

CONSTRAINT_NAMES = ("time_start", "time_end", "order", "budget", "distance")


def _norm(text: Any) -> str:
    return str(text).strip().lower()


def window_bounds(intent: Mapping[str, Any]) -> tuple[float | None, float | None]:
    """(start, end) in minutes from midnight of the requested date, as snapshot._fits_window reads it."""
    window, per_service = _extract_windows(intent.get("time"))
    if per_service:
        raise NotImplementedError("per-service time windows are not supported")
    if not window:
        return None, None
    raw_start = window.get("start") or window.get("after")
    raw_end = window.get("end") or window.get("before")
    start = _time_of_day_minutes(str(raw_start)) if raw_start is not None else None
    end = _time_of_day_minutes(str(raw_end), is_end=True) if raw_end is not None else None
    if start is not None and end is not None and end <= start:
        end += 1440.0
    return start, end


def slot_interval(slot: Mapping[str, Any], day: str) -> tuple[float, float]:
    base = day or _slot_date(slot)
    return _minutes_from_day_start(str(slot["start"]), base), _minutes_from_day_start(str(slot["end"]), base)


def build_pool(intent: Mapping[str, Any], slots: Sequence[Mapping[str, Any]],
               shop_catalogue: Mapping[str, Any]) -> dict[str, list[Mapping[str, Any]]]:
    """Requested service -> slots on the requested date (and stated shop). Time is NOT filtered."""
    day = str(intent.get("date") or "")[:10]
    allowed = _resolve_allowed_vendor_ids(intent.get("shop"), shop_catalogue)
    pool: dict[str, list] = {str(s): [] for s in intent.get("services") or ()}
    keys = {_norm(s): s for s in pool}
    for slot in slots:
        key = keys.get(_norm(slot.get("service", "")))
        if key is not None and (not day or _slot_date(slot) == day) and _slot_matches_shop(slot, allowed):
            pool[key].append(slot)
    for items in pool.values():
        items.sort(key=slot_sort_key)
    return pool


def stated_constraints(intent: Mapping[str, Any]) -> list[str]:
    start, end = window_bounds(intent)
    present = {
        "time_start": start is not None,
        "time_end": end is not None,
        "order": len(sfcommon.clean_order(intent.get("order"), intent.get("services")) or []) >= 2,
        "budget": intent.get("budget") is not None,
        "distance": intent.get("distance") is not None,
    }
    return [n for n in CONSTRAINT_NAMES if present[n]]


def budget_sen(budget: Any) -> int:
    return math.floor(float(budget) * 100 + 1e-6)


class SmtCase:
    def __init__(self, intent: Mapping[str, Any], pool: Mapping[str, Sequence[Mapping[str, Any]]],
                 travel_matrix: Mapping[str, Any]) -> None:
        self.intent = intent
        self.services = sorted(pool)
        self.pool = {s: list(pool[s]) for s in self.services}
        self.names = stated_constraints(intent)
        self.ctx = z3.Context()
        self.solver = z3.SolverFor("QF_FD", ctx=self.ctx)
        self.empty = not self.services or any(not self.pool[s] for s in self.services)
        self.flags = {n: z3.Bool(n, self.ctx) for n in self.names}
        if not self.empty:
            self._encode(travel_matrix)

    def _encode(self, travel_matrix) -> None:
        ctx, add, intent = self.ctx, self.solver.add, self.intent
        day = str(intent.get("date") or "")[:10]
        self.x, lit = {}, {}
        for s in self.services:
            n = len(self.pool[s])
            width = max(1, n.bit_length())
            self.x[s] = z3.BitVec(f"x_{s}", width, ctx)
            add(z3.ULT(self.x[s], z3.BitVecVal(n, width, ctx)))
            lit[s] = [self.x[s] == z3.BitVecVal(i, width, ctx) for i in range(n)]
        self.lit = lit
        iv = {s: [(_parse_minutes(str(a["start"])), _parse_minutes(str(a["end"]))) for a in self.pool[s]]
              for s in self.services}
        vendor = {s: [_vendor_id(a) for a in self.pool[s]] for s in self.services}

        # Background: no overlap; travel gap between time-consecutive services
        for si, s in enumerate(self.services):
            for t in self.services[si + 1:]:
                for i, (a0, a1) in enumerate(iv[s]):
                    for j, (b0, b1) in enumerate(iv[t]):
                        if a0 + _EPS < b1 and b0 + _EPS < a1:
                            add(z3.Not(z3.And(lit[s][i], lit[t][j])))
                            continue
                        first, second = ((s, i), (t, j)) if (a0, a1) <= (b0, b1) else ((t, j), (s, i))
                        end_first, start_second = iv[first[0]][first[1]][1], iv[second[0]][second[1]][0]
                        need, _ = _lookup_travel(vendor[first[0]][first[1]], vendor[second[0]][second[1]],
                                                 travel_matrix)
                        if start_second - end_first + _EPS >= need:
                            continue
                        between = [lit[u][k] for u in self.services if u not in (s, t)
                                   for k, (c0, c1) in enumerate(iv[u])
                                   if end_first <= c0 + _EPS and c1 <= start_second + _EPS]
                        add(z3.Or(z3.Not(lit[s][i]), z3.Not(lit[t][j]), *between, ctx))

        # Tracked user constraints
        start, end = window_bounds(intent)
        limit_km = intent.get("distance")
        for s in self.services:
            for i, slot in enumerate(self.pool[s]):
                s0, s1 = slot_interval(slot, day)
                if "time_start" in self.flags and s0 < start - 1e-9:
                    add(z3.Implies(self.flags["time_start"], z3.Not(lit[s][i]), ctx))
                if "time_end" in self.flags and s1 > end + 1e-9:
                    add(z3.Implies(self.flags["time_end"], z3.Not(lit[s][i]), ctx))
                if "distance" in self.flags and _lookup_kl_distance_km(slot) > float(limit_km) + _EPS:
                    add(z3.Implies(self.flags["distance"], z3.Not(lit[s][i]), ctx))
        if "order" in self.flags:
            keys = {_norm(s): s for s in self.services}
            chain = sfcommon.clean_order(intent.get("order"), intent.get("services"))
            for p, q in zip(chain, chain[1:]):
                p, q = keys[_norm(p)], keys[_norm(q)]
                for i, (_, a1) in enumerate(iv[p]):
                    for j, (b0, _) in enumerate(iv[q]):
                        if b0 + _EPS < a1:
                            add(z3.Implies(self.flags["order"], z3.Not(z3.And(lit[p][i], lit[q][j])), ctx))
        if "budget" in self.flags:
            total = z3.BitVecVal(0, 32, ctx)
            for s in self.services:
                price = z3.BitVec(f"price_{s}", 32, ctx)
                for i, slot in enumerate(self.pool[s]):
                    add(z3.Implies(lit[s][i], price == z3.BitVecVal(int(round(float(slot["price"]) * 100)), 32, ctx),
                                   ctx))
                total = total + price
            limit = budget_sen(intent["budget"])
            add(z3.Implies(self.flags["budget"],
                           z3.ULE(total, z3.BitVecVal(limit, 32, ctx)) if limit >= 0 else z3.BoolVal(False, ctx), ctx))

    def check(self, active: Sequence[str] | None = None) -> tuple[bool, list | None, list[str]]:
        """(sat, plan slots or None, unsat core) with the given tracked constraints switched on."""
        active = self.names if active is None else [n for n in active if n in self.flags]
        if self.empty:
            return False, None, []
        result = self.solver.check(*[self.flags[n] for n in active])
        if result == z3.sat:
            model = self.solver.model()
            plan = [self.pool[s][model.eval(self.x[s], model_completion=True).as_long()] for s in self.services]
            return True, plan, []
        if result != z3.unsat:
            raise RuntimeError(f"Z3 returned {result}")
        core = {str(c) for c in self.solver.unsat_core()}
        return False, None, [n for n in CONSTRAINT_NAMES if n in core]

    def minimal_core(self) -> list[str]:
        """Subset-minimal unsatisfiable set of tracked constraints (deletion filtering).

        [] means unsatisfiable by the background alone (or a service has no slot at all).
        """
        sat, _, core = self.check()
        if sat:
            raise ValueError("satisfiable: there is no unsat core")
        for name in list(core):
            if name not in core:
                continue
            sat, _, smaller = self.check([n for n in core if n != name])
            if not sat:
                core = smaller
        return core

    def plan_feasible(self, plan: Sequence[Mapping[str, Any]]) -> bool:
        """Z3 label of one given plan (all stated constraints on)."""
        chosen = {s["slot_id"] for s in plan}
        self.solver.push()
        try:
            for s in self.services:
                self.solver.add(z3.Or(*[self.lit[s][i] for i, a in enumerate(self.pool[s]) if a["slot_id"] in chosen],
                                      self.ctx))
            return self.check()[0]
        finally:
            self.solver.pop()


def check(intent, pool, travel_matrix):
    """One-shot: {'sat', 'plan', 'core'} with a subset-minimal core when unsat."""
    case = SmtCase(intent, pool, travel_matrix)
    sat, plan, _ = case.check()
    return {"sat": sat, "plan": plan, "core": [] if sat else case.minimal_core()}
