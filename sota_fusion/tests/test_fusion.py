import itertools
import random

import pytest

import llm_repair
import repair
import smt_core
from engine.scheduler import classify_plan
from engine.snapshot import _fits_window

DAY = "2025-07-17"
CLOCK = "2025-07-15T09:00:00+08:00"


def hm(m):
    return f"{DAY}T{m // 60:02d}:{m % 60:02d}:00+08:00"


def slot(sid, service, vendor, start, end, price=50, km=2.0):
    return {"slot_id": sid, "service": service, "vendor_id": vendor, "date": DAY, "start": hm(start),
            "end": hm(end), "price": price, "review_score": 4.0, "distance_from_kl_km": km}


def matrix(vendors, minutes=30):
    return {a: {b: {"travel_minutes": float(minutes), "distance_km": 3.0} for b in vendors if b != a}
            for a in vendors}


M = matrix(["a", "b", "c"])


def intent(services=("Hair", "Nail"), start=None, end=None, order=None, budget=None, distance=None):
    window = {k: v for k, v in (("start", start), ("end", end)) if v}
    return {"services": list(services), "date": DAY, "time": window or None, "order": order, "budget": budget,
            "distance": distance}


def two(gap=30, p1=50, p2=50):
    return {"Hair": [slot("h", "Hair", "a", 600, 660, p1)], "Nail": [slot("n", "Nail", "b", 660 + gap, 720 + gap, p2)]}


# ---- boundary equality -------------------------------------------------------

@pytest.mark.parametrize("gap,ok", [(30, True), (29, False), (31, True)])
def test_gap_equal_to_travel_is_feasible(gap, ok):
    assert smt_core.check(intent(), two(gap), M)["sat"] is ok


@pytest.mark.parametrize("budget,ok", [(43.2, True), (43.19, False)])
def test_price_equal_to_budget_is_feasible(budget, ok):
    assert smt_core.check(intent(budget=budget), two(p1=21.6, p2=21.6), M)["sat"] is ok


def test_window_and_distance_boundaries():
    assert smt_core.check(intent(start="10:00", end="12:30", distance=2.0), two(), M)["sat"]
    assert smt_core.check(intent(start="10:01"), two(), M)["core"] == ["time_start"]
    assert smt_core.check(intent(end="12:29"), two(), M)["core"] == ["time_end"]
    assert smt_core.check(intent(distance=1.999), two(), M)["core"] == ["distance"]


# ---- order -------------------------------------------------------------------

def test_order_is_a_tracked_assumption():
    assert smt_core.check(intent(order=["Hair", "Nail"]), two(), M)["sat"]
    result = smt_core.check(intent(order=["Nail", "Hair"]), two(), M)
    assert not result["sat"] and result["core"] == ["order"]
    # the engine calls the same plan a travel-buffer violation
    plan = [two()["Hair"][0], two()["Nail"][0]]
    assert classify_plan(plan, intent(order=["Nail", "Hair"]), M).violations == {"travel-buffer"}


def test_travel_only_between_consecutive_services():
    far = matrix(["a", "b", "c"], 0)
    far["a"]["c"]["travel_minutes"] = 500.0
    pool = {"Gym": [slot("g", "Gym", "b", 660, 720)], "Hair": [slot("h", "Hair", "a", 600, 660)],
            "Nail": [slot("n", "Nail", "c", 720, 780)]}
    assert smt_core.check(intent(("Gym", "Hair", "Nail")), pool, far)["sat"]
    del pool["Gym"]
    assert not smt_core.check(intent(), pool, far)["sat"]


# ---- random cases against brute force ---------------------------------------

def random_case(seed):
    rng = random.Random(seed)
    vendors = ["a", "b", "c"]
    mat = {a: {b: {"travel_minutes": float(rng.choice([0, 10, 30, 90])), "distance_km": 3.0}
               for b in vendors if b != a} for a in vendors}
    services = ["Gym", "Hair", "Nail"][: rng.choice([2, 3])]
    pool = {}
    for s in services:
        pool[s] = []
        for i in range(rng.randint(1, 4)):
            start = rng.randrange(540, 1020, 30)
            pool[s].append(slot(f"{s}{i}", s, rng.choice(vendors), start, start + rng.choice([30, 60, 90]),
                                rng.choice([20, 50, 80]), rng.choice([1.0, 4.0, 9.0])))
    it = intent(services,
                start=rng.choice([None, "10:00", "12:00"]), end=rng.choice([None, "13:00", "15:00"]),
                order=rng.choice([None, services[:2], services[::-1]]),
                budget=rng.choice([None, 60, 130]), distance=rng.choice([None, 1.0, 5.0]))
    return it, pool, mat


def engine_ok(it, plan, mat):
    return classify_plan(plan, it, mat).is_feasible and all(_fits_window(a, it.get("time"), DAY) for a in plan)


def plans(pool):
    return list(itertools.product(*[pool[s] for s in sorted(pool)]))


def drop(it, names):
    out = dict(it)
    window = dict(it.get("time") or {})
    for n in names:
        if n == "time_start":
            window.pop("start")
        elif n == "time_end":
            window.pop("end")
        else:
            out[n] = None
    out["time"] = window or None
    return out


@pytest.mark.parametrize("seed", range(150))
def test_z3_and_minimal_core_match_brute_force(seed):
    it, pool, mat = random_case(seed)
    every = plans(pool)
    truth = any(engine_ok(it, p, mat) for p in every)
    solver = smt_core.SmtCase(it, pool, mat)
    assert solver.check()[0] == truth
    for p in every:
        assert solver.plan_feasible(p) == engine_ok(it, p, mat)
    if truth:
        return
    core = solver.minimal_core()
    names = solver.names
    feasible_with = lambda active: any(engine_ok(drop(it, set(names) - set(active)), p, mat) for p in every)
    if not core:
        assert not feasible_with([])
        return
    assert not feasible_with(core)
    for n in core:
        assert feasible_with([c for c in core if c != n])


def brute_repair(it, pool, mat, pinned=()):
    """(fewest constraints changed, then cheapest) over all plans and subsets, independently."""
    stated = [n for n in smt_core.stated_constraints(it) if n not in pinned]
    mins = lambda t: int(t[11:13]) * 60 + int(t[14:16])
    clock = lambda t: int(t[:2]) * 60 + int(t[3:])
    best = None
    for p in plans(pool):
        for size in range(len(stated) + 1):
            hits = [s for s in itertools.combinations(stated, size) if engine_ok(drop(it, s), p, mat)]
            if not hits:
                continue
            cost = 0.0
            for n in hits[0]:
                if n == "time_start":
                    cost += (clock(it["time"]["start"]) - min(mins(a["start"]) for a in p)) / 60
                elif n == "time_end":
                    cost += (max(mins(a["end"]) for a in p) - clock(it["time"]["end"])) / 60
                elif n == "order":
                    cost += 1
                elif n == "budget":
                    cost += (sum(a["price"] for a in p) - it["budget"]) / it["budget"]
                else:
                    cost += (max(a["distance_from_kl_km"] for a in p) - it["distance"]) / it["distance"]
            key = (size, round(cost, 9))
            best = key if best is None else min(best, key)
            break
    return best


@pytest.mark.parametrize("seed", range(150))
def test_repair_is_minimal(seed):
    it, pool, mat = random_case(seed)
    rng = random.Random(seed + 1000)
    stated = smt_core.stated_constraints(it)
    pinned = rng.sample(stated, min(1, len(stated))) if seed % 2 else []
    result = repair.repair(it, CLOCK, pinned=pinned, pool=pool, matrix=mat)
    expected = brute_repair(it, pool, mat, pinned)
    if expected is None:
        assert result["kind"] == "unrepairable"
        return
    best = result["best"]
    assert (len(best["changed"]), best["cost"]) == pytest.approx(expected)
    assert result["kind"] == ("pool_cap" if expected[0] == 0 else "repair")
    for proposal in [best, *result["menu"].values()]:
        assert not set(proposal["changed"]) & set(pinned)
        assert proposal["certified"] and proposal["requires_confirmation"]
        assert "selected_plan_id" not in proposal


def test_pinned_constraint_is_respected():
    it = intent(end="12:00", budget=90)
    free = repair.repair(it, CLOCK, pool=two(), matrix=M)
    assert free["kind"] == "unrepairable" or free["best"]["changed"] == ["time_end", "budget"]
    assert repair.repair(it, CLOCK, pinned=["budget"], pool=two(), matrix=M)["kind"] == "unrepairable"


def test_pool_cap():
    result = repair.repair(intent(end="13:00"), CLOCK, pool=two(), matrix=M)
    assert result["kind"] == "pool_cap" and result["best"]["changed"] == [] and result["best"]["cost"] == 0


def test_world_pool_drops_slots_before_clock():
    it = {**intent(("Hair",)), "date": "2025-07-16"}
    pool = repair.world_pool(it, "2025-07-16T13:00:00+08:00")
    assert pool["Hair"] and min(a["start"] for a in pool["Hair"]) >= "2025-07-16T13:00:00+08:00"


# ---- LLM loop with a fake client --------------------------------------------

class Fake:
    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def __call__(self, system, prompt, schema, *, tag):
        self.prompts.append(prompt)
        field, value = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        return {"data": {"field": field, "new_value": value, "explanation": ""},
                "usage": {"prompt_tokens": 10, "output_tokens": 2}, "cached": False}


def loop(it, client, **kw):
    return llm_repair.run_loop("t", it, CLOCK, client, pool=two(), matrix=M, **kw)


def test_loop_invalid_refused_then_accepted():
    fake = Fake(("budget", "200"), ("time_end", "11:00"), ("time_end", "13:00"))
    result = loop(intent(end="12:00"), fake)
    assert result["success"] and result["iterations"] == 3 and result["changed"] == ["time_end"]
    assert result["cost"] == 1.0 and result["certified"] and result["tokens"]["prompt_tokens"] == 30
    assert result["history"][0]["outcome"].startswith("invalid")
    assert "unsat_core" in fake.prompts[0]


def test_loop_respects_pin_and_stops_at_ten():
    fake = Fake(("time_end", "13:00"))
    result = loop(intent(end="12:00"), fake, pinned=["time_end"])
    assert not result["success"] and result["iterations"] == 10 and result["changed"] == []
    assert "will not change" in result["history"][0]["outcome"]
    assert "proposed_plan_id" not in result


def test_loop_no_reason_hides_core_and_info():
    fake = Fake(("time_end", "13:00"))
    loop(intent(end="12:00"), fake, no_reason=True)
    assert "unsat_core" not in fake.prompts[0] and "collected_info" not in fake.prompts[0]


def test_loop_already_feasible_makes_no_call():
    fake = Fake(("time_end", "13:00"))
    result = loop(intent(end="13:00"), fake)
    assert result["success"] and result["llm_calls"] == 0 and not fake.prompts
