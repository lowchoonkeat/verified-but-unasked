"""Re-run the A3I-0 cases saved as "unavailable" (e.g. Gemini 503), in a copy of the results.

The original results folder is only read. The copy under results/a3i0_rerun/<pack> loses its
"unavailable" prediction rows, then evaluation.run_conditions --resume fills in the missing cases.
An existing copy is resumed as it is. Exit codes: 0 done, 3 done but run_conditions reported
non-ok cases, 2 Gemini quota exhausted, 1 refused.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CODE = ROOT / "code"
SOURCE_ROOT = CODE / "results"
DEST_ROOT = ROOT / "sota_fusion" / "results" / "a3i0_rerun"
BRANCH = "unleaked-eval-packs"
# pack -> (source results folder, number of cases in the pack)
PACKS = {
    "dev-v4": ("devv4-a3i0-2026-12-22", 40),
    "real-v2": ("realv2-a3i0-2026-12-22", 55),
    "test-v4": ("testv4-a3i0-2026-12-22", 200),
}
DERIVED = ("summary.json", "case_scores.jsonl", "tables.md")


class Refused(Exception):
    pass


def rows_of(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_bytes().splitlines() if line.strip()]


def check_code_tree() -> None:
    def git(*args: str) -> str:
        return subprocess.run(["git", "--no-optional-locks", "-C", str(CODE), *args],
                              capture_output=True, text=True, check=True).stdout.strip()

    if git("status", "--porcelain"):
        raise Refused(f"{CODE} has uncommitted changes")
    branch = git("branch", "--show-current")
    if branch != BRANCH:
        raise Refused(f"{CODE} is on branch {branch!r}, expected {BRANCH!r}")


def prepare(pack: str) -> tuple[Path, list[str]] | None:
    """Return (copy folder, removed case ids), or None if the pack is skipped."""
    name, n_cases = PACKS[pack]
    source, dest = SOURCE_ROOT / name, DEST_ROOT / pack
    pred = source / "predictions.jsonl"
    data = pred.read_bytes() if pred.exists() else b""
    digest = hashlib.sha256(data).hexdigest()

    if dest.exists():
        info_path = dest / "rerun_info.json"
        if not info_path.exists():
            raise Refused(f"{dest} exists but has no rerun_info.json")
        info = json.loads(info_path.read_text(encoding="utf-8"))
        if info["source_predictions_sha256"] != digest:
            raise Refused(f"{pred} changed since {dest} was made")
        print(f"{pack}: resuming existing copy {dest}; removed when it was made: {len(info['removed_case_ids'])}")
        return dest, info["removed_case_ids"]

    lines = [line for line in data.splitlines(keepends=True) if line.strip()]
    if len(lines) < n_cases:
        print(f"{pack}: skipped, source is not finished ({len(lines)}/{n_cases} cases)")
        return None
    rows = [json.loads(line) for line in lines]
    if len(rows) != n_cases or len({r["case_id"] for r in rows}) != n_cases:
        raise Refused(f"{pred} does not hold exactly one row for each of the {n_cases} cases")
    if not data.endswith(b"\n"):
        raise Refused(f"{pred} does not end with a newline; an appended row would be corrupted")
    removed = [r["case_id"] for r in rows if r["status"] == "unavailable"]
    if not removed:
        print(f"{pack}: skipped, no unavailable rows")
        return None

    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f".{pack}-tmp-", dir=dest.parent))
    shutil.copytree(source, tmp, dirs_exist_ok=True)
    kept = [line for line, row in zip(lines, rows) if row["status"] != "unavailable"]
    (tmp / "predictions.jsonl").write_bytes(b"".join(kept))
    for derived in DERIVED:
        (tmp / derived).unlink(missing_ok=True)
    (tmp / "rerun_info.json").write_text(json.dumps({
        "source": str(source),
        "source_predictions_sha256": digest,
        "removed_case_ids": removed,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }, indent=2), encoding="utf-8")
    tmp.rename(dest)
    print(f"{pack}: copied to {dest}; removed {len(removed)} unavailable row(s): {', '.join(removed)}")
    return dest, removed


def print_statuses(prepared: dict[str, tuple[Path, list[str]]]) -> None:
    for pack, (dest, removed) in prepared.items():
        status = {r["case_id"]: r["status"] for r in rows_of(dest / "predictions.jsonl")}
        for case_id in removed:
            print(f"{pack} {case_id}: {status.get(case_id, 'not saved')}")


def run(packs: list[str], prepare_only: bool) -> int:
    if not prepare_only:
        check_code_tree()
    prepared = {}
    for pack in packs:
        result = prepare(pack)
        if result:
            prepared[pack] = result
    if prepare_only:
        return 0

    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    final = 0
    for pack, (dest, _) in prepared.items():
        print(f"{pack}: running A3I-0 resume", flush=True)
        code = subprocess.run(
            [sys.executable, "-m", "evaluation.run_conditions", "--pack", pack, "--conditions", "A3I-0",
             "--out", str(dest.resolve()), "--resume"], cwd=CODE, env=env).returncode
        if code not in (0, 3):
            print(f"{pack}: run_conditions returned {code}; stopping", file=sys.stderr)
            final = code
            break
        final = final or code
    print_statuses(prepared)
    return final


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pack", nargs="+", choices=list(PACKS), default=["dev-v4", "real-v2"])
    ap.add_argument("--prepare-only", action="store_true", help="only make the copies; run nothing")
    args = ap.parse_args(argv)
    try:
        return run(list(dict.fromkeys(args.pack)), args.prepare_only)
    except Refused as exc:
        print(f"Refused: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
