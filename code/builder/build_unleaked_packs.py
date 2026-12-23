"""Build new pack versions in which every case shows candidate slots.

Run from the repo root:
    python -m builder.build_unleaked_packs            # dry run: build and check in memory, write nothing
    python -m builder.build_unleaked_packs --write    # write option-a-pack-v4 and real-user-pack-v2

In option-a-pack-v3 and real-user-pack-v1 a case is ambiguous exactly when candidate_slots is empty,
and A3I-0 is shown the slots, so the empty list gives the label away. This builder reads those packs
and their world snapshot. Cases that have slots are copied unchanged. Cases without slots get
candidate_slots and vendor_opening_hours from build_pool, which sees only the case_id, canonical
intent, clock, world and pack family, never a label. Every other field, the empty reference
included, is unchanged: completing such a case is scored as wrong whatever the plan.
Existing pack files are never overwritten.
"""
import argparse
import json
import random
import sys
from dataclasses import dataclass

from builder.build_case_pack import PACK_DIR as PARENT_OPTION_A_DIR
from builder.build_case_pack import SPLITS, hhmm, sha, slot_record
from builder.build_real_user_pack import CAP_K, CATEGORIES, MAX_SERVICES, PACK_NAME, hours_on, minutes, pools_for
from builder.build_real_user_pack import PACK_DIR as PARENT_REAL_DIR
from builder.cases_construct import WINDOWS, bind_pools
from common.paths import OPTION_A, REAL_USER, SNAPSHOT, SNAPSHOT_14D

SYNTHETIC_DATES = ("2025-07-16", "2025-07-17", "2025-07-18")
SYNTHETIC_CAPS = (8, 10, 12)
WHOLE_DAY_END = 10 ** 4  # no end: to closing, including after midnight
DATE_ATTEMPTS = 20

RULE = (
    "Cases with candidate slots are copied unchanged from the parent pack. A case without slots gets pools "
    "from its case_id, canonical intent, clock, the world and the pack family only (no label), with "
    "random.Random('unleaked-pool:<case_id>'). Services: the requested in-scope categories in order, first 3. "
    "Date: the annotated date if the world has slots on it and it is not before the clock date, else sampled "
    "(synthetic: uniform from 16/17/18 July; real: from the valid annotated dates of all cases in the pack, "
    "with multiplicity). Window: the annotated window if any, else synthetic: one of cases_construct.WINDOWS, "
    "uniform; real: opening to closing (from the clock on its own day). Cap per service: synthetic 4 with "
    "probability 0.5, else uniform from 8/10/12; real 12. Pools by cases_construct.bind_pools. If a pool is "
    "empty, the window is first widened to the whole day, then the date is resampled. Opening hours follow "
    "each family's parent builder."
)


@dataclass(frozen=True)
class Family:
    name: str  # "synthetic" or "real"
    dates: tuple[str, ...]  # dates to sample from


def valid_date(day, clock, world_dates):
    return bool(day) and day in world_dates and day >= clock[:10]


def make_family(name, cases, world):
    """Built from canonical intents and clocks only."""
    if name == "synthetic":
        return Family(name, SYNTHETIC_DATES)
    world_dates = {s["date"] for s in world["slots"]}
    return Family(name, tuple(
        c["reference"]["canonical_intent"]["date"] for c in cases
        if valid_date(c["reference"]["canonical_intent"].get("date"), c["scenario_clock_iso"], world_dates)))


def build_pool(case_id, intent, clock_iso, world, family):
    """(candidate_slots, vendor_opening_hours, provenance) for one request. Sees no label."""
    rng = random.Random(f"unleaked-pool:{case_id}")
    world_dates = {s["date"] for s in world["slots"]}
    requested = intent.get("services") or []
    services = [s for s in requested if s in CATEGORIES.values()][:MAX_SERVICES]
    if not services:
        raise SystemExit(f"{case_id}: no in-scope service in {requested}")
    provenance = {"case_id": case_id, "services": "annotated" if services == requested else "truncated"}
    dates = [d for d in family.dates if d >= clock_iso[:10]]

    day = intent.get("date")
    provenance["date"] = "annotated"
    if not valid_date(day, clock_iso, world_dates):
        day = rng.choice(dates)
        provenance["date"] = "sampled"

    def clock_start(start, on_day):
        return max(start, minutes(clock_iso[11:16])) if on_day == clock_iso[:10] else start

    if family.name == "real":
        start, end = pools_for({**intent, "date": day}, clock_iso)
        provenance["window"] = "annotated" if intent.get("time") else "default"
        cap = CAP_K
        provenance["cap"] = "fixed"
    else:
        window = intent.get("time_window")
        if window:
            start, end = window["start_min"], window["end_min"]
            provenance["window"] = "annotated"
        else:
            _, start, end = rng.choice(WINDOWS)
            provenance["window"] = "sampled"
        start = clock_start(start, day)
        cap = 4 if rng.random() < 0.5 else rng.choice(SYNTHETIC_CAPS)
        provenance["cap"] = "sampled"

    fallbacks = []
    pools = bind_pools(world["slots"], services, day, start, end, cap)
    if not all(pools):
        fallbacks.append("window_widened")
        provenance["window"] = "widened"
        pools = bind_pools(world["slots"], services, day, clock_start(0, day), WHOLE_DAY_END, cap)
    attempts = 0
    while not all(pools):
        attempts += 1
        if attempts > DATE_ATTEMPTS:
            raise SystemExit(f"{case_id}: no slots for {services} after {DATE_ATTEMPTS} date attempts")
        if "date_resampled" not in fallbacks:
            fallbacks.append("date_resampled")
        day = rng.choice(dates)
        provenance["date"] = "sampled"
        pools = bind_pools(world["slots"], services, day, clock_start(0, day), WHOLE_DAY_END, cap)

    vendors = {v["vendor_id"]: v for v in world["vendors"]}
    records = [slot_record(s, vendors[s["vendor_id"]]) for pool in pools for s in pool]
    involved = sorted({s["vendor_id"] for pool in pools for s in pool})
    if family.name == "real":
        hours = {vid: hours_on(vendors[vid], day) for vid in involved}
    else:  # as builder.build_case_pack.build_split
        hours = {vid: {"open": hhmm(vendors[vid]["open_min"]),
                       "close": hhmm(vendors[vid]["close_min"] - 1440 * vendors[vid]["close_day_offset"]),
                       "close_day_offset": vendors[vid]["close_day_offset"]} for vid in involved}
    provenance.update({"service_values": services, "date_value": day, "cap_value": cap, "fallbacks": fallbacks})
    return records, hours, provenance


def fill_cases(cases, world, family):
    """(new cases, provenance list): cases with slots unchanged, the others given pools."""
    out, provenance = [], []
    for case in cases:
        if case["candidate_slots"]:
            out.append(case)
            continue
        slots, hours, record = build_pool(case["case_id"], case["reference"]["canonical_intent"],
                                          case["scenario_clock_iso"], world, family)
        out.append({**case, "candidate_slots": slots, "vendor_opening_hours": hours})
        provenance.append(record)
    return out, provenance


def check_reproduces_parent(cases, world, family):
    """The pool function must give the parent's own pools for the cases that already have slots."""
    differs = []
    for case in cases:
        if case["candidate_slots"]:
            slots, hours, _ = build_pool(case["case_id"], case["reference"]["canonical_intent"],
                                         case["scenario_clock_iso"], world, family)
            if slots != case["candidate_slots"] or hours != case["vendor_opening_hours"]:
                differs.append(case["case_id"])
    if differs:
        raise SystemExit(f"build_pool does not reproduce the parent pools of {differs}")
    return sum(bool(c["candidate_slots"]) for c in cases)


# new version -> (parent folder, pack files, world snapshot, family)
TARGETS = {
    "option-a-pack-v4": (PARENT_OPTION_A_DIR, tuple(f"{n}_pack.json" for n in SPLITS.values()), SNAPSHOT,
                         "synthetic"),
    "real-user-pack-v2": (PARENT_REAL_DIR, (PACK_NAME,), SNAPSHOT_14D, "real"),
}
OUT_DIRS = {"option-a-pack-v4": OPTION_A / "pack" / "option-a-pack-v4",
            "real-user-pack-v2": REAL_USER / "pack" / "real-user-pack-v2"}


def build_pack(version, filename):
    parent_dir, _, snapshot, family_name = TARGETS[version]
    parent_path = parent_dir / filename
    parent = json.loads(parent_path.read_text(encoding="utf-8"))
    world = json.loads(snapshot.read_text(encoding="utf-8"))
    family = make_family(family_name, parent["cases"], world)
    if family_name == "real":
        check_reproduces_parent(parent["cases"], world, family)
    cases, provenance = fill_cases(parent["cases"], world, family)
    parent_sha = sha(parent_path)
    meta = {**parent["pack"], "version": version, "parent_version": parent["pack"]["version"],
            "parent_sha256": parent_sha,
            "built_from_sha256": {f"{parent_dir.name}/{filename}": parent_sha, snapshot.name: sha(snapshot)},
            "unleaked_rule": RULE, "pool_provenance": provenance}
    return {"pack": meta, "cases": cases}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)

    built = {v: {f: build_pack(v, f) for f in target[1]} for v, target in TARGETS.items()}
    for version, packs in built.items():
        for filename, pack in packs.items():
            records = pack["pack"]["pool_provenance"]
            print(f"{version}/{filename}: {len(pack['cases'])} cases, {len(records)} given pools, "
                  f"dates sampled {sum(r['date'] == 'sampled' for r in records)}, "
                  f"windows sampled {sum(r['window'] == 'sampled' for r in records)}, "
                  f"default {sum(r['window'] == 'default' for r in records)}, "
                  f"widened {sum(r['window'] == 'widened' for r in records)}, "
                  f"services truncated {sum(r['services'] == 'truncated' for r in records)}")
            for r in records:
                if r["fallbacks"]:
                    print(f"  fallback {r['case_id']}: {r['fallbacks']}")
    if not args.write:
        print("Dry run: built and checked in memory, nothing written. Re-run with --write.")
        return 0

    taken = [str(d) for d in OUT_DIRS.values() if d.exists()]
    if taken:
        raise SystemExit(f"already exists, nothing written: {taken}")
    for version, packs in built.items():
        out = OUT_DIRS[version]
        out.mkdir(parents=True, exist_ok=False)  # a new version folder each time
        sums = []
        for filename, pack in packs.items():
            path = out / filename
            with path.open("x", encoding="utf-8") as fh:  # exclusive create: never overwrite a pack
                json.dump(pack, fh, ensure_ascii=False, indent=1)
            sums.append(f"{sha(path)}  {path.name}\n")
            print(f"Wrote {path} ({path.stat().st_size // 1024} KB)")
        with (out / "SHA256SUMS").open("x", encoding="utf-8") as fh:
            fh.write("".join(sums))
    return 0


if __name__ == "__main__":
    sys.exit(main())
