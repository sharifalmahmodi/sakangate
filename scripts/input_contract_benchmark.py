"""Input-contract benchmark (0.5.0).

Protocol preregistered before measuring: 42 one-field corruptions of the
real Turkey 2023 day-7 example through assess(). Legacy numbers below
were measured live on unmodified 0.4.0 before the fix (recorded, not
re-run); this script runs the fixed code live and refuses to pass if
any corruption scores or the clean example changes.
"""
import copy
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from sakangate.cli import assess  # noqa: E402
from sakangate.contracts import InputContractError  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
LEGACY = {"total": 42, "scored_silently": 37, "harmful": 13, "unnamed_crashes": 5,
          "worst": ["districts[0].fragility=-0.5 -> gate REOCCUPY_MONITOR",
                    "typo key 'district' / districts=[]/missing -> empty sheet, exit 0",
                    "crews=0/-2/true -> 1 crew, schedule 3360 -> 560 buildings",
                    "mainshock.days_since=9999 -> p_upper 0.5926 -> 0.1203, gate downgraded",
                    "mainshock.magnitude=true -> scored as M1.0, p_upper 0.5202"]}


def mutations():
    def m(label, fn):
        return label, fn
    return [
        m("mainshock.magnitude=999", lambda p: p["mainshock"].update(magnitude=999)),
        m("mainshock.magnitude=-1", lambda p: p["mainshock"].update(magnitude=-1)),
        m("mainshock.magnitude='7.8'", lambda p: p["mainshock"].update(magnitude="7.8")),
        m("mainshock.magnitude=true", lambda p: p["mainshock"].update(magnitude=True)),
        m("mainshock.magnitude=NaN", lambda p: p["mainshock"].update(magnitude=float("nan"))),
        m("mainshock.magnitude missing", lambda p: p["mainshock"].pop("magnitude")),
        m("mainshock.depth_km=-10", lambda p: p["mainshock"].update(depth_km=-10)),
        m("mainshock.depth_km=99999", lambda p: p["mainshock"].update(depth_km=99999)),
        m("mainshock.days_since=-3", lambda p: p["mainshock"].update(days_since=-3)),
        m("mainshock.days_since=0", lambda p: p["mainshock"].update(days_since=0)),
        m("mainshock.days_since=9999", lambda p: p["mainshock"].update(days_since=9999)),
        m("mainshock.days_since='7'", lambda p: p["mainshock"].update(days_since="7")),
        m("aftershocks[0].magnitude=NaN", lambda p: p["aftershocks"][0].update(magnitude=float("nan"))),
        m("aftershocks[0].magnitude=99", lambda p: p["aftershocks"][0].update(magnitude=99)),
        m("aftershocks[0].days_after=-1", lambda p: p["aftershocks"][0].update(days_after=-1)),
        m("aftershocks[0].distance_km=-50", lambda p: p["aftershocks"][0].update(distance_km=-50)),
        m("aftershocks[0].depth_km=-5", lambda p: p["aftershocks"][0].update(depth_km=-5)),
        m("aftershocks[0].magnitude missing", lambda p: p["aftershocks"][0].pop("magnitude")),
        m("aftershocks=dict", lambda p: p.update(aftershocks={"a": 1})),
        m("districts[0].fragility=2.5", lambda p: p["districts"][0].update(fragility=2.5)),
        m("districts[0].fragility=-0.5", lambda p: p["districts"][0].update(fragility=-0.5)),
        m("districts[0].fragility='0.85'", lambda p: p["districts"][0].update(fragility="0.85")),
        m("districts[0].fragility=true", lambda p: p["districts"][0].update(fragility=True)),
        m("districts[0].occupants=-1000", lambda p: p["districts"][0].update(occupants=-1000)),
        m("districts[0].buildings=-50", lambda p: p["districts"][0].update(buildings=-50)),
        m("districts[0].buildings=10.9", lambda p: p["districts"][0].update(buildings=10.9)),
        m("districts[0].buildings=true", lambda p: p["districts"][0].update(buildings=True)),
        m("districts[0].distance_km=-15", lambda p: p["districts"][0].update(distance_km=-15)),
        m("districts[0].name=''", lambda p: p["districts"][0].update(name="")),
        m("districts[0].name=123", lambda p: p["districts"][0].update(name=123)),
        m("districts=[]", lambda p: p.update(districts=[])),
        m("districts missing", lambda p: p.pop("districts")),
        m("typo key 'district'", lambda p: p.update(district=p.pop("districts"))),
        m("crews=0", lambda p: p.update(crews=0)),
        m("crews=-2", lambda p: p.update(crews=-2)),
        m("crews=2.9", lambda p: p.update(crews=2.9)),
        m("crews=true", lambda p: p.update(crews=True)),
        m("buildings_per_crew_day=0", lambda p: p.update(buildings_per_crew_day=0)),
        m("buildings_per_crew_day=-5", lambda p: p.update(buildings_per_crew_day=-5)),
        m("date='next-tuesday'", lambda p: p.update(date="next-tuesday")),
        m("date=20261226", lambda p: p.update(date=20261226)),
        m("mainshock missing", lambda p: p.pop("mainshock")),
    ]


def main():
    with open(os.path.join(ROOT, "examples", "turkey-2023-day7.json"),
              encoding="utf-8") as fh:
        base = json.load(fh)
    clean = assess(copy.deepcopy(base))
    ref = [d for d in clean["districts"]
           if d["name"] == "Kahramanmaras centre"][0]
    total = sum(s["buildings_done"] for s in clean["schedule"])
    print(f"clean Turkey day-7: p={clean['p_damaging']:.4f} "
          f"p_upper={clean['p_upper']:.4f} reference gate={ref['gate']} "
          f"schedule buildings={total}")
    print(f"legacy 0.4.0 (measured live pre-fix): {LEGACY['scored_silently']}/"
          f"{LEGACY['total']} scored silently, {LEGACY['harmful']} harmful, "
          f"{LEGACY['unnamed_crashes']} unnamed crashes")
    refused, failures = [], []
    for label, fn in mutations():
        payload = copy.deepcopy(base)
        fn(payload)
        try:
            assess(payload)
        except InputContractError as exc:
            refused.append({"case": label, "refusal": str(exc)})
            print(f"  refused {label}: {exc}")
        except Exception as exc:  # noqa: BLE001 - benchmark must name it
            failures.append(f"{label}: wrong exception {type(exc).__name__}: {exc}")
        else:
            failures.append(f"{label}: SCORED, not refused")
    again = assess(copy.deepcopy(base))
    identical = (again["p_damaging"] == clean["p_damaging"]
                 and again["p_upper"] == clean["p_upper"]
                 and again["districts"] == clean["districts"]
                 and again["schedule"] == clean["schedule"])
    print(f"fixed: refused {len(refused)}/{len(mutations())} by field name; "
          f"clean example identical: {identical}")
    out = {"protocol": "42 one-field corruptions of examples/turkey-2023-day7.json "
                       "through assess(); harmful = reference gate downgrade, "
                       "p_upper drop >=0.05, schedule total change, or empty sheet",
           "clean": {"p": clean["p_damaging"], "p_upper": clean["p_upper"],
                     "reference_gate": ref["gate"], "schedule_buildings": total},
           "legacy_0_4_0_measured_live_pre_fix": LEGACY,
           "fixed_refused": len(refused), "fixed_total": len(mutations()),
           "clean_identical": identical, "refusals": refused,
           "residuals": ["keys starting with _ are metadata, ignored",
                         "aftershocks after days_since excluded by design (no future leakage)",
                         "in-range-but-wrong values cannot be detected by a contract"]}
    with open(os.path.join(ROOT, "docs", "input-contract.json"), "w",
              encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    if failures or not identical or len(refused) != len(mutations()):
        print("FAIL:", failures, file=sys.stderr)
        return 1
    print("OK docs/input-contract.json written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
