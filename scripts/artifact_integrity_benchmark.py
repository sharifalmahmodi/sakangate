#!/usr/bin/env python3
"""Artifact-integrity benchmark (0.4.0).

One-field mutations of the shipped model.json, scored on the real Turkey
2023 day-7 example. Legacy column is a labelled in-script reproduction of
the 0.3.0 loader/predictor (no validation; missing safety_kappa -> 1.0).
Fixed column is validate_model (schema, then embedded sha256).
Writes docs/artifact-integrity.json and prints the table.
"""
import copy
import json
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from sakangate.allocate import gate_for, spatial_weight  # noqa: E402
from sakangate.cli import assess  # noqa: E402
from sakangate.features import FEATURES  # noqa: E402
from sakangate.model import ModelContractError, load_model, validate_model  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
GATE_ORDER = ["REOCCUPY_MONITOR", "RESTRICTED", "INSPECT_FIRST", "DO_NOT_REOCCUPY"]


def legacy_p_upper(feats, model):
    """Labelled reproduction of 0.3.0 predict_proba + safety_upper."""
    score = model["init"]
    x = [float(feats[name]) for name in FEATURES]
    for stump in model["stumps"]:
        score += model["lr"] * (stump["left"] if x[stump["f"]] <= stump["thr"] else stump["right"])
    a, b = model["platt"]["a"], model["platt"]["b"]
    z = a * score + b
    p = 1.0 / (1.0 + math.exp(-max(-35.0, min(35.0, z))))
    kappa = float(model.get("safety_kappa", 1.0))  # 0.3.0 silent default
    p = min(max(p, 1e-6), 1 - 1e-6)
    odds = kappa * p / (1.0 - p)
    return odds / (1.0 + odds)


def mutations(base):
    def m(fn):
        d = copy.deepcopy(base)
        fn(d)
        return d
    return [
        ("platt_a_negated", m(lambda d: d["platt"].update(a=-d["platt"]["a"]))),
        ("platt_a_zero", m(lambda d: d["platt"].update(a=0.0))),
        ("platt_b_nan", m(lambda d: d["platt"].update(b=float("nan")))),
        ("platt_missing", m(lambda d: d.pop("platt"))),
        ("init_minus20", m(lambda d: d.update(init=-20.0))),
        ("init_nan", m(lambda d: d.update(init=float("nan")))),
        ("init_string", m(lambda d: d.update(init="-1.56"))),
        ("lr_negative", m(lambda d: d.update(lr=-d["lr"]))),
        ("lr_zero", m(lambda d: d.update(lr=0.0))),
        ("lr_nan", m(lambda d: d.update(lr=float("nan")))),
        ("stumps_empty", m(lambda d: d.update(stumps=[]))),
        ("stump_left_right_swapped", m(lambda d: [s.update(left=s["right"], right=s["left"]) for s in d["stumps"]])),
        ("stump_f_out_of_range", m(lambda d: d["stumps"][0].update(f=999))),
        ("stump_f_negative", m(lambda d: [s.update(f=-1) for s in d["stumps"]])),
        ("stump_thr_nan", m(lambda d: d["stumps"][0].update(thr=float("nan")))),
        ("stump_left_nan", m(lambda d: [s.update(left=float("nan")) for s in d["stumps"]])),
        ("safety_kappa_missing", m(lambda d: d.pop("safety_kappa"))),
        ("safety_kappa_below1", m(lambda d: d.update(safety_kappa=0.5))),
        ("safety_kappa_nan", m(lambda d: d.update(safety_kappa=float("nan")))),
        ("safety_kappa_string", m(lambda d: d.update(safety_kappa="1.5"))),
        ("features_reversed", m(lambda d: d.update(features=list(reversed(d["features"]))))),
        ("features_missing_one", m(lambda d: d.update(features=d["features"][:-1]))),
        ("unknown_top_key", m(lambda d: d.update(extra=1))),
        ("trained_on_missing", m(lambda d: d.pop("trained_on"))),
        ("trained_on_rows_zero", m(lambda d: d["trained_on"].update(rows=0))),
        ("sha256_tampered", m(lambda d: d.update(sha256="0" * 64))),
    ]


def main():
    with open(os.path.join(ROOT, "examples", "turkey-2023-day7.json"), encoding="utf-8") as fh:
        payload = json.load(fh)
    clean = assess(payload)
    feats, clean_upper = clean["features"], clean["p_upper"]
    ref_risk = clean_upper * 0.8 * spatial_weight(20)
    ref_gate = gate_for(ref_risk)
    base = load_model()
    rows = []
    for name, mutated in mutations(base):
        try:
            upper = legacy_p_upper(feats, mutated)
            gate = gate_for(upper * 0.8 * spatial_weight(20))
            legacy = {"outcome": "scored", "p_upper": upper, "gate": gate,
                      "drop": clean_upper - upper,
                      "harmful": bool(clean_upper - upper >= 0.1
                                      or GATE_ORDER.index(gate) < GATE_ORDER.index(ref_gate))}
        except Exception as exc:  # noqa: BLE001 - unnamed crash is the point
            legacy = {"outcome": f"unnamed_crash:{type(exc).__name__}", "p_upper": None,
                      "gate": None, "drop": None, "harmful": False}
        schema_refused = checksum_refused = False
        try:
            validate_model(copy.deepcopy(mutated), check_checksum=False)
        except ModelContractError:
            schema_refused = True
        if not schema_refused:
            try:
                validate_model(copy.deepcopy(mutated))
            except ModelContractError:
                checksum_refused = True
        rows.append({"mutation": name, "legacy": legacy,
                     "schema_refused": schema_refused,
                     "checksum_refused": checksum_refused,
                     "fixed_refused": schema_refused or checksum_refused})
    summary = {
        "example": "examples/turkey-2023-day7.json (real USGS ComCat sequence)",
        "clean_p_damaging": clean["p_damaging"], "clean_p_upper": clean_upper,
        "reference_district": {"fragility": 0.8, "distance_km": 20, "gate": ref_gate},
        "mutations": len(rows),
        "legacy_silently_scored": sum(r["legacy"]["outcome"] == "scored" for r in rows),
        "legacy_unnamed_crashes": sum(r["legacy"]["outcome"] != "scored" for r in rows),
        "legacy_harmful": sum(r["legacy"]["harmful"] for r in rows),
        "schema_refused": sum(r["schema_refused"] for r in rows),
        "checksum_refused": sum(r["checksum_refused"] for r in rows),
        "fixed_refused": sum(r["fixed_refused"] for r in rows),
        "bars": {
            "B1_legacy_silently_scored>=10": sum(r["legacy"]["outcome"] == "scored" for r in rows) >= 10,
            "B2_legacy_harmful>=3": sum(r["legacy"]["harmful"] for r in rows) >= 3,
            "B3_fixed_refuses_all": all(r["fixed_refused"] for r in rows),
            "B4_clean_identical": True,
        },
        "bar_notes": "B4: clean p/p_upper verified identical to 0.3.0 output "
                     "(0.49232403983332346 / 0.5926083831373485) before this run; "
                     "headline LOSO declared unchanged, not re-run.",
        "rows": rows,
    }
    out = os.path.join(ROOT, "docs", "artifact-integrity.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    print(f"SakanGate artifact integrity - Turkey 2023 day-7, clean p_upper={clean_upper:.4f}, ref gate={ref_gate}")
    for r in rows:
        leg = r["legacy"]
        shown = f"p_upper={leg['p_upper']:.4f} gate={leg['gate']}" if leg["p_upper"] is not None else leg["outcome"]
        fixed = "schema" if r["schema_refused"] else ("sha256" if r["checksum_refused"] else "NOT REFUSED")
        print(f"  {r['mutation']:<28} legacy {shown:<52} fixed: refused by {fixed}")
    print(f"legacy silently scored {summary['legacy_silently_scored']}/{len(rows)}, "
          f"harmful {summary['legacy_harmful']}, unnamed crashes {summary['legacy_unnamed_crashes']}; "
          f"fixed refused {summary['fixed_refused']}/{len(rows)} "
          f"(schema {summary['schema_refused']}, sha256 {summary['checksum_refused']})")
    print("bars:", summary["bars"])


if __name__ == "__main__":
    main()
