import pytest

import fusion
import sfcommon
from evaluation.scoring import ConditionPrediction

INTENT = {"services": ["Hair", "Nail"], "date": "2025-07-17", "time": {"start": "13:00", "end": "17:00"},
          "order": None, "budget": 100, "distance": None}


def pred(cond, status="completed", intent=INTENT, plan="x|y"):
    return ConditionPrediction(case_id="c", condition=cond, config_id=cond, status=status, extracted_intent=intent,
                               selected_plan_id=plan if status == "completed" else None)


def test_gate_keeps_a4_when_a4_stopped():
    out = fusion.fuse("gate", pred("A4", "needs_review"), pred("B"))
    assert out.status == "needs_review" and out.selected_plan_id is None and out.condition == "gate"


def test_gate_uses_b_when_a4_completed():
    assert fusion.fuse("gate", pred("A4"), pred("B", plan="p|q")).selected_plan_id == "p|q"
    assert fusion.fuse("gate", pred("A4"), pred("B", "clarification")).status == "clarification"


def test_agree_uses_b_only_when_intents_are_equal_under_the_repo_view():
    same = {**INTENT, "services": ["Nail", "Hair"], "budget": 100.0}
    out = fusion.fuse("agree", pred("A4"), pred("B", intent=same, plan="p|q"))
    assert out.status == "completed" and out.selected_plan_id == "p|q"


@pytest.mark.parametrize("change", [{"budget": 101}, {"order": ["Hair", "Nail"]}, {"time": {"start": "13:00"}},
                                    {"date": "2025-07-18"}])
def test_agree_clarifies_on_any_difference(change):
    out = fusion.fuse("agree", pred("A4"), pred("B", intent={**INTENT, **change}))
    assert out.status == "clarification" and out.selected_plan_id is None
    assert out.status_reason == "fusion_disagreement"


def test_agree_keeps_a4_status_and_needs_b_completed():
    assert fusion.fuse("agree", pred("A4", "outside_research_scope"), pred("B")).status == "outside_research_scope"
    assert fusion.fuse("agree", pred("A4"), pred("B", "clarification")).status == "clarification"


def test_partial_b_predictions_are_refused(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sfcommon, "RESULTS", tmp_path)
    sfcommon.append_jsonl(tmp_path / "formaliser_test" / "predictions.jsonl",
                          {**pred("B").to_dict(), "case_id": "test_S1_001"})
    assert fusion.main(["--packs", "test"]) == 1
    assert "partial (1/200" in capsys.readouterr().err
    assert not (tmp_path / "fusion").exists()
