"""Offline tests of the REPAIR_HARD_PLAN.md programs: no server, no network."""

import json
import subprocess
import sys

import pytest

import sfcommon

import analyse_repair_hard as analyse
import llm_repair
import repair_hard_cases as cases_mod
import run_repair_hard as runner
from local_client import LocalJSON

CASES = cases_mod.OUT / "cases.json"


@pytest.fixture(scope="module")
def cases():
    if not CASES.exists():
        pytest.skip("cases not generated yet")
    return json.loads(CASES.read_text(encoding="utf-8"))


def test_case_file_follows_the_plan(cases):
    assert [sum(c["group"] == g for c in cases) for g in (1, 2, 3)] == [30, 30, 30]
    assert len({json.dumps(c["intent"], sort_keys=True) for c in cases if c["group"] > 1}) == 60
    for case in cases:
        assert case["intent"] == sfcommon.engine_intent(case["intent"])
        assert list(case["intent"]) == ["services", "date", "time", "order", "budget", "distance"]
        assert case["min_changes"] == case["group"] == len(case["exact_changed"])
    for group in (2, 3):
        counts = {}
        for case in cases:
            if case["group"] == group:
                key = tuple(case["exact_changed"])
                counts[key] = counts.get(key, 0) + 1
        assert max(counts.values()) <= cases_mod.SET_CAP


def test_drawn_values_stay_in_range():
    import random

    rng = random.Random(1)
    for _ in range(500):
        intent = cases_mod.draw(rng)
        assert len(intent["services"]) in (2, 3) and intent["date"] in cases_mod.DATES
        assert "08:30" <= intent["time"]["start"] < intent["time"]["end"] <= "21:00"
        assert intent["budget"] is None or 47 <= intent["budget"] <= 242
        assert intent["distance"] is None or 0.5 <= intent["distance"] <= 9.4
        assert intent["order"] is None or sorted(intent["order"]) == sorted(intent["services"])


def test_screen_agrees_with_the_exact_repair():
    import random

    rng = random.Random(7)
    for _ in range(25):
        intent = cases_mod.draw(rng)
        exact = cases_mod.repair.repair(intent, cases_mod.CLOCK)
        kind, n, changed = cases_mod.screen(intent)
        assert kind == exact["kind"]
        if kind == "repair":
            assert n == len(exact["best"]["changed"])
            assert changed is None or changed == exact["best"]["changed"]


def test_generation_is_repeatable():
    first = cases_mod.generate(per_group=1, max_draws=12)
    second = cases_mod.generate(per_group=1, max_draws=12, workers=2)
    assert json.dumps(first) == json.dumps(second)


def test_verifier_blocks_the_repair_modules_and_agrees(cases):
    pick = [next(c for c in cases if c["group"] == g) for g in (1, 2)]
    script = ("import json,sys; import verify_repair_hard as v; "
              "print(json.dumps([v.check(c)[2] for c in json.loads(sys.stdin.read())])); "
              "assert sys.modules['repair'] is None and sys.modules['llm_repair'] is None")
    done = subprocess.run([sys.executable, "-B", "-c", script], input=json.dumps(pick), text=True,
                          capture_output=True, cwd=sfcommon.HERE)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == [[], []]
    wrong = dict(pick[1], min_changes=1)
    script = ("import json,sys; import verify_repair_hard as v; "
              "print(json.dumps(v.check(json.loads(sys.stdin.read()))[2]))")
    done = subprocess.run([sys.executable, "-B", "-c", script], input=json.dumps(wrong), text=True,
                          capture_output=True, cwd=sfcommon.HERE)
    assert json.loads(done.stdout)


class _Unreadable(LocalJSON):
    def _post(self, body):
        self.prompts.append(json.loads(body)["messages"][1]["content"])
        return {"choices": [{"message": {"content": "not json"}, "finish_reason": "length"}], "usage": {}}


def test_unreadable_answers_count_as_ten_invalid_proposals_and_resume(cases, tmp_path):
    client = _Unreadable(tmp_path / "calls.jsonl", model="qwen3-8b", gguf_sha256="x")
    client.prompts = []
    case = next(c for c in cases if c["group"] == 2)
    rows = runner.run([case], client, tmp_path, model="qwen3-8b", mode="reasons")
    assert rows[0]["iterations"] == llm_repair.MAX_ITERATIONS == 10 and not rows[0]["success"]
    assert all(h["outcome"].startswith("invalid") for h in rows[0]["history"])
    assert not rows[0]["solved_minimum"]
    # the history grows, so every prompt (the cache key) of a case is different
    assert client.calls_made == 10 and len(set(client.prompts)) == 10
    runner.run([case], client, tmp_path, model="qwen3-8b", mode="reasons")
    assert client.calls_made == 10


def test_mcnemar_and_holm():
    assert analyse.mcnemar_exact(0, 0) == 1.0
    assert analyse.mcnemar_exact(5, 0) == pytest.approx(0.0625)
    assert analyse.mcnemar_exact(8, 2) == pytest.approx(0.109375)
    assert analyse.holm([0.01, 0.04, 0.03, 0.005]) == pytest.approx([0.03, 0.06, 0.06, 0.02])


def test_analysis_marks_missing_and_tests_complete_data():
    cases = [{"case_id": f"c{g}{i}", "group": g} for g in (1, 2, 3) for i in range(2)]

    def rows(ok):
        return [{"case_id": c["case_id"], "success": ok, "solved_minimum": ok, "excess_cost": 0.5,
                 "iterations": 3} for c in cases]

    partial = analyse.analyse(cases, {("qwen3-8b", "reasons"): rows(True), ("qwen3-8b", "noreason"): rows(False)})
    assert [t.get("status") for t in partial["primary_tests"]] == [None, None, "missing", "missing"]
    assert partial["primary_tests"][0]["holm_p"] == "missing"
    assert "missing" in analyse.markdown(partial)
    full = analyse.analyse(cases, {(m, d): rows(d == "reasons") for m in analyse.MODELS for d in analyse.MODES})
    assert [(t["b"], t["c"]) for t in full["primary_tests"]] == [(4, 0)] * 4
    assert full["primary_tests"][0]["holm_p"] == pytest.approx(0.5)
