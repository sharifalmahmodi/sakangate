#!/usr/bin/env python3
"""Catalog-extract invariance benchmark (0.2.0 depth).

Training features come from a strict catalog contract: USGS ComCat
M>=4.5 events within 300 km of the mainshock (train.py sequence_events,
fetch_data.py minmagnitude). In 0.1.0 derive() enforced only the time
window, so feeding a wider regional extract (here: <=1000 km) silently
skewed counts, rates, max_aft/Bath gap, energy and the secondary-
triggering boost, while frac_near collapsed and scaled the Omori
expectation down — the net direction was not guaranteed conservative.

This script re-measures that on the real catalog: declustered M>=6.5
mainshocks exactly as train.py, decision days 1/3/7/14/30, shipped
model + safety kappa, reference district fragility 0.8 at 20 km.
"before" = derive(enforce_contract=False) on the wide extract (0.1.0
behaviour); "contract" = the <=300 km extract; "after" = default
derive() on the wide extract, which must be exactly invariant.
Bars were pre-registered before measuring (gate flips >=1%, dangerous
downgrades >=0.5%, or mean |dp_upper| >=0.01); all three tripped.
The M>=4.5 floor cannot be measured from this M>=4.5 catalog and is
contract parity, declared as such.

Usage: python3 scripts/catalog_extract_benchmark.py --workdir ../sakangate-work
Writes docs/catalog-extract.json. numpy only (via train.py).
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

from sakangate.allocate import GATE_THRESHOLDS, gate_for, spatial_weight  # noqa: E402
from sakangate.features import DECISION_DAYS, derive  # noqa: E402
from sakangate.model import load_model, predict_proba, safety_upper  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    args = ap.parse_args()
    cat = train.load_catalog(args.workdir)
    mains = train.decluster(cat)
    model = load_model()
    ref = 0.8 * spatial_weight(20.0)
    order = [g for _, g in GATE_THRESHOLDS]  # strictest first

    rows = []
    for i in mains:
        idx, dt, dist = train.sequence_events(cat, i, max_days=120, max_km=1000)
        wide = [{"days_after": float(dt[k]), "magnitude": float(cat["mag"][idx[k]]),
                 "distance_km": float(dist[k]), "depth_km": float(cat["depth"][idx[k]])}
                for k in range(len(idx))]
        contract = [a for a in wide if a["distance_km"] <= 300]
        for T in DECISION_DAYS:
            fc, _ = derive(cat["mag"][i], cat["depth"][i], T, contract)
            fb, _ = derive(cat["mag"][i], cat["depth"][i], T, wide,
                           enforce_contract=False)
            fa, extras = derive(cat["mag"][i], cat["depth"][i], T, wide)
            pc = safety_upper(predict_proba(fc, model), model)
            pb = safety_upper(predict_proba(fb, model), model)
            pa = safety_upper(predict_proba(fa, model), model)
            rows.append({"T": T, "pc": pc, "pb": pb, "pa": pa,
                         "gc": gate_for(pc * ref), "gb": gate_for(pb * ref),
                         "dropped_far": extras["dropped_far"]})

    n = len(rows)
    flips = [r for r in rows if r["gc"] != r["gb"]]
    down = [r for r in flips if order.index(r["gb"]) > order.index(r["gc"])]
    out = {
        "protocol": "declustered M>=6.5 mainshocks as train.py; decision days "
                    "1/3/7/14/30; contract extract <=300 km vs wide <=1000 km; "
                    "shipped model + safety kappa; reference district "
                    "fragility 0.8 at 20 km",
        "mainshocks": len(mains),
        "judgements": n,
        "before_0_1_0": {
            "gate_flip_share": round(len(flips) / n, 4),
            "dangerous_downgrade_share": round(len(down) / n, 4),
            "upgrade_share": round((len(flips) - len(down)) / n, 4),
            "mean_abs_dp_upper": round(
                sum(abs(r["pb"] - r["pc"]) for r in rows) / n, 4),
            "mean_signed_dp_upper": round(
                sum(r["pb"] - r["pc"] for r in rows) / n, 4),
            "p95_abs_dp_upper": round(
                sorted(abs(r["pb"] - r["pc"]) for r in rows)[int(0.95 * n)], 4),
            "max_abs_dp_upper": round(
                max(abs(r["pb"] - r["pc"]) for r in rows), 4),
            "share_dp_gt_0_05": round(
                sum(1 for r in rows if abs(r["pb"] - r["pc"]) > 0.05) / n, 4),
            "flip_share_by_decision_day": {
                str(T): round(
                    sum(1 for r in rows if r["T"] == T and r["gc"] != r["gb"])
                    / max(sum(1 for r in rows if r["T"] == T), 1), 4)
                for T in DECISION_DAYS},
        },
        "after_0_2_0": {
            "max_abs_dp_upper_wide_vs_contract": max(
                abs(r["pa"] - r["pc"]) for r in rows),
            "mean_dropped_far_per_judgement": round(
                sum(r["dropped_far"] for r in rows) / n, 2),
        },
        "magnitude_floor": "M>=4.5 enforced for contract parity; not "
                           "measurable from this M>=4.5 catalog",
    }
    path = os.path.join(HERE, "..", "docs", "catalog-extract.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
    print(json.dumps(out, indent=2))
    print("wrote", path)


if __name__ == "__main__":
    main()
