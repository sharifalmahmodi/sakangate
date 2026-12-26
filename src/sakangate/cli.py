"""CLI: sakangate assess input.json [--json] [--no-safety]"""
import argparse
import json
import sys

from .allocate import sakan_allocate
from .contracts import validate_payload
from .features import derive
from .model import ModelContractError, load_model, model_fingerprint, predict_proba, safety_upper
from .report import render


def assess(payload, use_safety=True):
    validate_payload(payload)  # 0.5.0 input contract, refused by field name
    main = payload["mainshock"]
    days = float(main["days_since"])
    feats, extras = derive(main["magnitude"], main["depth_km"], days,
                           payload.get("aftershocks", []))
    model = load_model()
    p = predict_proba(feats, model)
    p_upper = safety_upper(p, model) if use_safety else p
    districts = payload.get("districts", [])
    schedule, district_results = sakan_allocate(
        districts, p_upper, days,
        crews=payload.get("crews", 3),
        buildings_per_crew_day=payload.get("buildings_per_crew_day", 25),
        omori_p=extras["omori_p"])
    return {
        "mainshock": {"magnitude": main["magnitude"], "depth_km": main["depth_km"],
                      "days_since": days},
        "p_damaging": p, "p_upper": p_upper,
        "n_aftershocks": extras["n_aftershocks"], "n55": extras["n55"],
        "dropped_far": extras["dropped_far"],
        "dropped_small": extras["dropped_small"],
        "dropped_duplicates": extras["dropped_duplicates"],
        "max_aft": extras["max_aft"],
        "expected_damaging_plain": extras["expected_damaging_plain"],
        "expected_damaging_adapted": extras["expected_damaging_adapted"],
        "omori_p": extras["omori_p"],
        "model_fingerprint": model_fingerprint(model),
        "sheet_valid_for": payload.get("date"),
        "features": feats,
        "districts": district_results,
        "schedule": schedule,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(prog="sakangate", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("assess", help="assess one mainshock sequence from a JSON file")
    a.add_argument("input")
    a.add_argument("--json", action="store_true", help="print JSON instead of the sheet")
    a.add_argument("--no-safety", action="store_true",
                   help="gate on the raw probability instead of the safety upper bound")
    args = parser.parse_args(argv)
    try:
        with open(args.input, encoding="utf-8") as fh:
            payload = json.load(fh)
    except OSError as exc:
        print(f"sakangate: cannot read input: {exc}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"sakangate: input is not valid JSON: {exc}", file=sys.stderr)
        return 2
    try:
        result = assess(payload, use_safety=not args.no_safety)
    except ModelContractError as exc:
        print(f"sakangate: refusing model artifact: {exc}", file=sys.stderr)
        return 3
    except ValueError as exc:
        print(f"sakangate: refusing input: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(render(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
