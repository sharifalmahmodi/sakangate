#!/usr/bin/env python3
"""Duplicate-identity invariance benchmark (0.3.0 depth).

0.2.0 enforced the training catalog contract (M>=4.5 within 300 km) at
runtime, but the tool still had no notion of record identity: exact-
duplicate aftershock records — as produced by merging catalog extracts
from two agencies, or re-appending an updated extract — were counted
twice in every count/rate/energy feature and in the M>=5.5 secondary-
triggering boost. Duplicates are in-contract, so the 0.2.0 filter
cannot catch them. The same identity gap collapsed two districts
sharing a name into one merged crew-schedule line.

This script re-measures that on the real catalog: declustered M>=6.5
mainshocks exactly as train.py, contract extract, decision days
1/3/7/14/30, shipped model + safety kappa, reference district
fragility 0.8 at 20 km. Primary scenario: the contract extract
concatenated with itself (two identical agency extracts merged).
Secondary: only M>=5.5 records duplicated (both agencies report the
large events, one reports the small ones). "before" =
derive(dedupe=False) (0.2.0 behaviour); "after" = default derive(),
which must be exactly invariant. A guardrail counts natural exact-
tuple collisions among distinct real events, at full precision and at
the shipped examples' rounding, so dedupe cannot silently delete real
events. Bars were pre-registered before measuring (primary gate flips
>=1%, dangerous downgrades >=0.5%, or mean |dp_upper| >=0.01; natural
collisions 0 at full precision and <0.1% of events at example
rounding). The district-name demonstration uses a small synthetic
district set, declared as such (district inputs are operator planning
inputs; there is no real district dataset).

Usage: python3 scripts/duplicate_identity_benchmark.py --workdir ../sakangate-work
Writes docs/duplicate-identity.json. numpy only (via train.py).
"""
import argparse
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
spec = importlib.util.spec_from_file_location("train", os.path.join(HERE, "train.py"))
train = importlib.util.module_from_spec(spec)
spec.loader.exec_module(train)

from sakangate.allocate import (GATE_THRESHOLDS, gate_for,  # noqa: E402
                                sakan_allocate, spatial_weight)
from sakangate.features import DECISION_DAYS, derive  # noqa: E402
from sakangate.model import load_model, predict_proba, safety_upper  # noqa: E402

ORDER = [g for _, g in GATE_THRESHOLDS]  # strictest first


def scenario_stats(rows, before_key, gate_before_key):
    n = len(rows)
    flips = [r for r in rows if r["gc"] != r[gate_before_key]]
    down = [r for r in flips if ORDER.index(r[gate_before_key]) > ORDER.index(r["gc"])]
    return {
        "gate_flip_share": round(len(flips) / n, 4),
        "dangerous_downgrade_share": round(len(down) / n, 4),
        "upgrade_share": round((len(flips) - len(down)) / n, 4),
        "mean_abs_dp_upper": round(
            sum(abs(r[before_key] - r["pc"]) for r in rows) / n, 4),
        "mean_signed_dp_upper": round(
            sum(r[before_key] - r["pc"] for r in rows) / n, 4),
        "p95_abs_dp_upper": round(
            sorted(abs(r[before_key] - r["pc"]) for r in rows)[int(0.95 * n)], 4),
        "max_abs_dp_upper": round(
            max(abs(r[before_key] - r["pc"]) for r in rows), 4),
        "share_dp_gt_0_05": round(
            sum(1 for r in rows if abs(r[before_key] - r["pc"]) > 0.05) / n, 4),
        "flip_share_by_decision_day": {
            str(T): round(
                sum(1 for r in rows if r["T"] == T and r["gc"] != r[gate_before_key])
                / max(sum(1 for r in rows if r["T"] == T), 1), 4)
            for T in DECISION_DAYS},
    }


def district_name_demo():
    """Synthetic districts (declared): two distinct districts, one name."""
    districts = [
        {"name": "Centre", "distance_km": 10, "occupants": 5000,
         "fragility": 0.9, "buildings": 100},
        {"name": "Centre", "distance_km": 60, "occupants": 3000,
         "fragility": 0.85, "buildings": 100},
        {"name": "North", "distance_km": 40, "occupants": 2000,
         "fragility": 0.5, "buildings": 100},
    ]
    # 0.2.0 schedule merge, reimplemented verbatim in behaviour: entries
    # keyed by (day, district name), buildings summed under one line.
    raw = [{"day": 1, "district": "Centre", "buildings_done": 25},
           {"day": 1, "district": "Centre", "buildings_done": 25},
           {"day": 1, "district": "North", "buildings_done": 25}]
    merged, seen = [], {}
    for entry in raw:
        key = (entry["day"], entry["district"])
        if key in seen:
            seen[key]["buildings_done"] += entry["buildings_done"]
        else:
            seen[key] = dict(entry)
            merged.append(seen[key])
    refusal = None
    try:
        sakan_allocate(districts, 0.3, 7, crews=2, buildings_per_crew_day=25)
    except ValueError as exc:
        refusal = str(exc)
    return {
        "input": "synthetic: two distinct districts both named 'Centre' "
                 "(10 km and 60 km) plus 'North'",
        "before_0_2_0_day1_schedule_lines": merged,
        "before_note": "the two Centre districts collapse into one line "
                       "with summed buildings; which Centre a crew should "
                       "visit is unrecoverable from the schedule",
        "after_0_3_0": "refused with named ValueError" if refusal else "NOT REFUSED",
        "refusal_message": refusal,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    args = ap.parse_args()
    cat = train.load_catalog(args.workdir)
    mains = train.decluster(cat)
    model = load_model()
    ref = 0.8 * spatial_weight(20.0)

    rows = []
    guard = {"events": 0, "collisions_full": 0, "collisions_rounded": 0,
             "judgements_with_collision_rounded": 0}
    for i in mains:
        idx, dt, dist = train.sequence_events(cat, i, max_days=120, max_km=300)
        contract = [{"days_after": float(dt[k]), "magnitude": float(cat["mag"][idx[k]]),
                     "distance_km": float(dist[k]), "depth_km": float(cat["depth"][idx[k]])}
                    for k in range(len(idx))]
        doubled = contract + [dict(a) for a in contract]
        large_dup = contract + [dict(a) for a in contract if a["magnitude"] >= 5.5]
        for T in DECISION_DAYS:
            fc, _ = derive(cat["mag"][i], cat["depth"][i], T, contract)
            fb, _ = derive(cat["mag"][i], cat["depth"][i], T, doubled, dedupe=False)
            fa, extras_a = derive(cat["mag"][i], cat["depth"][i], T, doubled)
            fs, _ = derive(cat["mag"][i], cat["depth"][i], T, large_dup, dedupe=False)
            fsa, extras_sa = derive(cat["mag"][i], cat["depth"][i], T, large_dup)
            pc = safety_upper(predict_proba(fc, model), model)
            pb = safety_upper(predict_proba(fb, model), model)
            pa = safety_upper(predict_proba(fa, model), model)
            ps = safety_upper(predict_proba(fs, model), model)
            psa = safety_upper(predict_proba(fsa, model), model)
            in_window = [a for a in contract if 0 < a["days_after"] <= T]
            rows.append({
                "T": T, "pc": pc, "pb": pb, "pa": pa, "ps": ps, "psa": psa,
                "gc": gate_for(pc * ref), "gb": gate_for(pb * ref),
                "gs": gate_for(ps * ref),
                "dropped_duplicates": extras_a["dropped_duplicates"],
                "expected_duplicates": len(in_window),
                "dropped_duplicates_large": extras_sa["dropped_duplicates"],
                "expected_duplicates_large": sum(
                    1 for a in in_window if a["magnitude"] >= 5.5),
            })
            # Natural-collision guardrail on the distinct real events.
            full = {(a["days_after"], a["magnitude"], a["distance_km"],
                     a["depth_km"]) for a in in_window}
            rounded = {(round(a["days_after"], 3), round(a["magnitude"], 1),
                        round(a["distance_km"], 1), round(a["depth_km"], 3))
                       for a in in_window}
            guard["events"] += len(in_window)
            guard["collisions_full"] += len(in_window) - len(full)
            guard["collisions_rounded"] += len(in_window) - len(rounded)
            if len(in_window) > len(rounded):
                guard["judgements_with_collision_rounded"] += 1

    n = len(rows)
    out = {
        "protocol": "declustered M>=6.5 mainshocks as train.py; contract "
                    "extract (M>=4.5, <=300 km); decision days 1/3/7/14/30; "
                    "shipped model + safety kappa; reference district "
                    "fragility 0.8 at 20 km; primary = extract concatenated "
                    "with itself (two identical agency extracts merged); "
                    "secondary = only M>=5.5 records duplicated",
        "mainshocks": len(mains),
        "judgements": n,
        "primary_full_duplication": {
            "before_0_2_0": scenario_stats(rows, "pb", "gb"),
            "after_0_3_0": {
                "max_abs_dp_upper_doubled_vs_single": max(
                    abs(r["pa"] - r["pc"]) for r in rows),
                "dropped_duplicates_exact_in_all_judgements": all(
                    r["dropped_duplicates"] == r["expected_duplicates"]
                    for r in rows),
                "mean_dropped_duplicates_per_judgement": round(
                    sum(r["dropped_duplicates"] for r in rows) / n, 2),
            },
        },
        "secondary_large_event_duplication": {
            "before_0_2_0": scenario_stats(rows, "ps", "gs"),
            "after_0_3_0": {
                "max_abs_dp_upper_vs_single": max(
                    abs(r["psa"] - r["pc"]) for r in rows),
                "dropped_duplicates_exact_in_all_judgements": all(
                    r["dropped_duplicates_large"] == r["expected_duplicates_large"]
                    for r in rows),
            },
        },
        "natural_collision_guardrail": {
            "contract_events_across_judgements": guard["events"],
            "distinct_events_colliding_at_full_precision": guard["collisions_full"],
            "distinct_events_colliding_at_example_rounding": guard["collisions_rounded"],
            "colliding_share_at_example_rounding": round(
                guard["collisions_rounded"] / max(guard["events"], 1), 6),
            "judgements_with_a_rounded_collision":
                guard["judgements_with_collision_rounded"],
            "note": "rounding = days_after 3dp, magnitude 1dp, distance_km "
                    "1dp, depth_km 3dp, as in examples/*.json; a collision "
                    "means two distinct real events share the exact tuple "
                    "and dedupe would count them once",
        },
        "district_name_identity": district_name_demo(),
        "near_duplicates": "same event reported with slightly different "
                           "magnitude/location by another agency is NOT "
                           "merged (fuzzy matching could delete real "
                           "distinct events); declared limit, operator "
                           "deduplication still required there",
    }
    path = os.path.join(HERE, "..", "docs", "duplicate-identity.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
    print(json.dumps(out, indent=2))
    print("wrote", path)


if __name__ == "__main__":
    main()
