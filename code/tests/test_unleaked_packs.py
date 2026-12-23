"""option-a-pack-v4 and real-user-pack-v2: every case shows slots, chosen without seeing its label."""

import inspect
import json
from collections import Counter

import pytest

from builder.build_unleaked_packs import OUT_DIRS, TARGETS, build_pack, build_pool, fill_cases, make_family
from evaluation.adapter import A3I0Adapter, slot_sort_key
from evaluation.run_conditions import PACKS
from evaluation.runner import load_benchmark_pack

FILES = [(version, filename) for version, target in TARGETS.items() for filename in target[1]]
LABEL_FIELDS = ("is_ambiguous", "expected_status", "stratum", "target_trap", "phenomenon", "annotation_notes")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module", params=FILES, ids=[f"{v}/{f}" for v, f in FILES])
def packs(request):
    version, filename = request.param
    parent_dir, _, snapshot, family = TARGETS[version]
    path = OUT_DIRS[version] / filename
    return version, filename, read(parent_dir / filename), read(path), read(snapshot), family, path


def test_packs_entries_point_to_the_new_files():
    for name, old in (("dev-v4", "dev"), ("test-v4", "test"), ("real-v2", "real")):
        path, split, dataset = PACKS[name]
        assert path.exists() and split == PACKS[old][1] and dataset != PACKS[old][2]
        assert path.parent.name == dataset != PACKS[old][0].parent.name


def test_old_cases_with_slots_are_unchanged_and_others_only_gain_slots_and_hours(packs):
    _, _, parent, pack, *_ = packs
    assert [c["case_id"] for c in pack["cases"]] == [c["case_id"] for c in parent["cases"]]
    for old, new in zip(parent["cases"], pack["cases"]):
        if old["candidate_slots"]:
            assert new == old
        else:
            assert set(new) == set(old)
            for key in set(old) - {"candidate_slots", "vendor_opening_hours"}:
                assert new[key] == old[key], (old["case_id"], key)


def test_no_case_has_empty_slots(packs):
    pack = packs[3]
    assert all(c["candidate_slots"] and c["vendor_opening_hours"] for c in pack["cases"])


def test_rebuild_equals_the_written_file(packs):
    version, filename, *_, path = packs
    assert json.dumps(build_pack(version, filename), ensure_ascii=False, indent=1) == path.read_text(encoding="utf-8")


def test_pool_function_has_no_label_input(packs):
    _, _, parent, pack, world, family, _ = packs
    assert list(inspect.signature(build_pool).parameters) == ["case_id", "intent", "clock_iso", "world", "family"]
    cases = parent["cases"]
    # rotate every label field across cases; slots, hours and provenance must not move
    permuted = [{**c, **{k: cases[(i + 7) % len(cases)].get(k) for k in LABEL_FIELDS if k in c}}
                for i, c in enumerate(cases)]
    assert any(a["is_ambiguous"] != b["is_ambiguous"] for a, b in zip(cases, permuted))
    built, provenance = fill_cases(permuted, world, make_family(family, permuted, world))
    assert provenance == pack["pack"]["pool_provenance"]
    for new, again in zip(pack["cases"], built):
        assert again["candidate_slots"] == new["candidate_slots"]
        assert again["vendor_opening_hours"] == new["vendor_opening_hours"]


def test_slots_are_world_slots_on_one_date_after_the_clock(packs):
    _, _, _, pack, world, *_ = packs
    slots = {s["slot_id"]: s for s in world["slots"]}
    for c in pack["cases"]:
        shown = c["candidate_slots"]
        assert all(slots[s["slot_id"]]["category"] == s["service"] and slots[s["slot_id"]]["date"] == s["date"]
                   for s in shown), c["case_id"]
        assert len({s["date"] for s in shown}) == 1, c["case_id"]
        assert all(s["start"] >= c["scenario_clock_iso"] for s in shown), c["case_id"]
        assert max(Counter(s["service"] for s in shown).values()) <= 12, c["case_id"]
        assert set(c["vendor_opening_hours"]) == {s["vendor_id"] for s in shown}, c["case_id"]


def test_loads_and_the_a3i0_payload_always_has_plans_and_no_label(packs):
    path = packs[-1]
    inputs, refs, _ = load_benchmark_pack(path)
    assert len(inputs) == len(refs) == len(packs[3]["cases"])
    for case in inputs:
        pools = {}
        for slot in case.candidate_slots:
            pools.setdefault(str(slot["service"]), []).append(slot)
        for pool in pools.values():
            pool.sort(key=slot_sort_key)
        text, index_to_plan_id = A3I0Adapter._build_user_payload(case, pools, sorted(pools))
        assert index_to_plan_id and json.loads(text)["numbered_plans"], case.case_id
        for hidden in (case.case_id, "case_id", "is_ambiguous", "expected_status", "pool_provenance"):
            assert hidden not in text, (case.case_id, hidden)
