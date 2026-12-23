import json
from types import SimpleNamespace

import pytest

import rerun_unavailable as ru


def line(case_id, status):
    # Odd spacing and CRLF, so that re-serialising a kept row would be noticed
    return f'{{"case_id":  "{case_id}", "status": "{status}", "note": "\u00e9"}}\r\n'.encode("utf-8")


ROWS = [line("a", "completed"), line("b", "unavailable"), line("c", "schema_invalid"), line("d", "unavailable")]


def snapshot(folder):
    return {p.name: p.read_bytes() for p in folder.iterdir()}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(ru, "CODE", tmp_path / "code")
    monkeypatch.setattr(ru, "SOURCE_ROOT", tmp_path / "src")
    monkeypatch.setattr(ru, "DEST_ROOT", tmp_path / "dest")
    monkeypatch.setattr(ru, "PACKS", {"dev-v4": ("dev", 4), "real-v2": ("real", 4)})
    for name in ("dev", "real"):
        folder = tmp_path / "src" / name
        folder.mkdir(parents=True)
        (folder / "predictions.jsonl").write_bytes(b"".join(ROWS))
        for other in ("run_manifest.json", "model_attempts.jsonl", *ru.DERIVED):
            (folder / other).write_text(other)

    state = SimpleNamespace(dirty="", branch=ru.BRANCH, codes=[], runs=[], src=tmp_path / "src",
                            dest=tmp_path / "dest")

    def fake_run(cmd, **kwargs):
        if cmd[0] == "git":
            return SimpleNamespace(stdout=state.dirty if "status" in cmd else state.branch, returncode=0)
        state.runs.append((cmd, kwargs))
        return SimpleNamespace(returncode=state.codes.pop(0) if state.codes else 0)

    monkeypatch.setattr(ru.subprocess, "run", fake_run)
    return state


def test_removes_only_unavailable_and_leaves_source(env):
    before = snapshot(env.src / "dev")
    assert ru.main(["--prepare-only"]) == 0
    dest = env.dest / "dev-v4"
    assert (dest / "predictions.jsonl").read_bytes() == ROWS[0] + ROWS[2]  # schema_invalid kept
    assert snapshot(env.src / "dev") == before
    assert not any((dest / n).exists() for n in ru.DERIVED)
    assert (dest / "run_manifest.json").exists()
    info = json.loads((dest / "rerun_info.json").read_text(encoding="utf-8"))
    assert info["removed_case_ids"] == ["b", "d"]
    assert sorted(p.name for p in env.dest.iterdir()) == ["dev-v4", "real-v2"]
    assert env.runs == []


@pytest.mark.parametrize("rows", [ROWS[:3], [ROWS[0], ROWS[2], line("e", "completed"), line("f", "completed")]])
def test_skips_unfinished_or_nothing_to_redo(env, rows):
    (env.src / "dev" / "predictions.jsonl").write_bytes(b"".join(rows))
    assert ru.main(["--pack", "dev-v4"]) == 0
    assert not (env.dest / "dev-v4").exists()
    assert env.runs == []


def test_duplicate_case_is_refused(env):
    (env.src / "dev" / "predictions.jsonl").write_bytes(b"".join([*ROWS[:3], ROWS[0]]))
    assert ru.main(["--pack", "dev-v4"]) == 1
    assert env.runs == []


def test_runs_resume_on_the_copy(env):
    env.codes = [3, 0]
    assert ru.main([]) == 3
    cmd, kwargs = env.runs[0]
    assert cmd[1:] == ["-m", "evaluation.run_conditions", "--pack", "dev-v4", "--conditions", "A3I-0",
                       "--out", str((env.dest / "dev-v4").resolve()), "--resume"]
    assert kwargs["cwd"] == ru.CODE and kwargs["env"]["PYTHONDONTWRITEBYTECODE"] == "1"
    assert len(env.runs) == 2


def test_existing_copy_is_not_recopied(env):
    assert ru.main(["--pack", "dev-v4", "--prepare-only"]) == 0
    pred = env.dest / "dev-v4" / "predictions.jsonl"
    pred.write_bytes(pred.read_bytes() + line("b", "completed"))
    assert ru.main(["--pack", "dev-v4"]) == 0
    assert pred.read_bytes() == ROWS[0] + ROWS[2] + line("b", "completed")
    assert len(env.runs) == 1


def test_changed_source_is_refused(env):
    assert ru.main(["--pack", "dev-v4", "--prepare-only"]) == 0
    (env.src / "dev" / "predictions.jsonl").write_bytes(b"".join(ROWS[::-1]))
    assert ru.main(["--pack", "dev-v4"]) == 1
    assert env.runs == []


@pytest.mark.parametrize("code", [2, 1])
def test_quota_or_failure_stops_at_once(env, code):
    env.codes = [code]
    assert ru.main([]) == code
    assert len(env.runs) == 1


@pytest.mark.parametrize("attr,value", [("dirty", " M x.py"), ("branch", "main")])
def test_bad_code_tree_is_refused(env, attr, value):
    setattr(env, attr, value)
    assert ru.main([]) == 1
    assert env.runs == [] and not env.dest.exists()
