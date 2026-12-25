"""Human-readable report: English summary + Arabic RTL re-occupancy sheet."""
from .allocate import GATE_AR


def render(result):
    lines = []
    lines.append("SakanGate — aftershock-window re-occupancy & inspection gate")
    lines.append("=" * 64)
    m = result["mainshock"]
    lines.append(f"Mainshock M{m['magnitude']} depth {m['depth_km']} km, "
                 f"day {m['days_since']} after; aftershocks seen: {result['n_aftershocks']} "
                 f"(M>=5.5: {result['n55']}, largest M{result['max_aft']})")
    lines.append(f"P(damaging aftershock M>=5.5 within 150 km, next 14 days) = "
                 f"{result['p_damaging']:.1%}  (safety upper bound {result['p_upper']:.1%})")
    if result.get("model_fingerprint"):
        lines.append(f"Model fingerprint: {result['model_fingerprint']} "
                     f"(sha256 of shipped artifact, 0.4.0)")
    if result.get("sheet_valid_for"):
        lines.append(f"Sheet valid for: {result['sheet_valid_for']} "
                     f"(assessed day only; re-run tomorrow)")
    else:
        lines.append("Sheet valid for: date not supplied - valid only for the "
                     "assessed day; do not post a stale sheet.")
    lines.append(f"Omori-Utsu adapted expectation: {result['expected_damaging_adapted']:.2f} events "
                 f"(plain Omori {result['expected_damaging_plain']:.2f}); decay p={result['omori_p']:.2f}")
    dropped = result.get("dropped_far", 0) + result.get("dropped_small", 0)
    if dropped:
        lines.append(f"Catalog contract (M>=4.5 within 300 km, as trained): "
                     f"{result.get('dropped_far', 0)} far + "
                     f"{result.get('dropped_small', 0)} small events in the "
                     f"input were excluded, not counted.")
    if result.get("dropped_duplicates", 0):
        lines.append(f"Identity contract: {result['dropped_duplicates']} "
                     f"exact-duplicate aftershock record(s) in the input "
                     f"were counted once, not twice (merged extracts?).")
    lines.append("")
    lines.append("Districts (gate uses safety upper bound x fragility x distance weight):")
    for d in sorted(result["districts"], key=lambda s: -s["risk"]):
        done = f"inspection done day {d['done_day']}" if d["done_day"] else "not finished in horizon"
        lines.append(f"  {d['name']:<22} {d['distance_km']:>5.0f} km  fragility {d['fragility']:.2f}  "
                     f"risk {d['risk']:.3f}  {d['gate']:<18} {done}")
    lines.append("")
    lines.append("Crew schedule (SAKAN):")
    by_day = {}
    for s in result["schedule"]:
        by_day.setdefault(s["day"], []).append(f"{s['district']} ({s['buildings_done']} bldg)")
    for day in sorted(by_day):
        lines.append(f"  Day {day}: " + ", ".join(by_day[day]))
    lines.append("")
    lines.append("Arabic re-occupancy sheet / ورقة العودة للسكن:")
    for d in sorted(result["districts"], key=lambda s: -s["risk"]):
        lines.append(f"  {d['name']}: {GATE_AR[d['gate']]}")
    lines.append("تنبيه: هذه الأداة لا تحل محل مهندس إنشائي ولا تعليمات الدفاع المدني. "
                 "المباني المتشققة بشدة لا تُسكن مهما قال النموذج.")
    lines.append("Note: decision support only — never overrides a structural engineer "
                 "or civil-defence instructions. Visibly cracked buildings stay empty "
                 "whatever the model says.")
    return "\n".join(lines)
