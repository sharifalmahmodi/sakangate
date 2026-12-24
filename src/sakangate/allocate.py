"""SAKAN — Sequenced Aftershock-window Crew Allocation under Nonstationary
hazard. Original algorithm by Sharif Ahmed Mohammed Musaed AL-MAHMODI
(designed for this project; see docs/algorithms.md for formulation,
complexity, ablations and the defence explanation). AI assistance disclosed
in README.

Problem it solves: after a mainshock, inspection crew-days are scarce and
the hazard decays roughly like 1/t, so *when* a district is inspected is
worth almost as much as *whether*. Static priority lists (distance-first,
damage-first) ignore the decay, travel between districts, and the fact that
a district cleared late has already survived most of the hazard window
uninspected. SAKAN schedules crew-days day by day, each day choosing the
district with the highest marginal protected-occupant value per crew-day,
where value = occupants x fragility x spatial hazard weight x remaining
hazard share after that day (Omori decay), minus a travel penalty from the
crew's previous district, subject to a fairness floor: every high-fragility
district must be started within the first two days if capacity allows, so
remote fragile districts are not starved by the greedy term.
"""
import math

GATE_THRESHOLDS = (  # (min risk, gate) on p_upper * fragility * spatial weight
    (0.20, "DO_NOT_REOCCUPY"),
    (0.08, "INSPECT_FIRST"),
    (0.03, "RESTRICTED"),
    (0.0, "REOCCUPY_MONITOR"),
)
GATE_AR = {
    "DO_NOT_REOCCUPY": "لا تعودوا للسكن",
    "INSPECT_FIRST": "فحص أولًا قبل السكن",
    "RESTRICTED": "سكن مقيّد بحذر",
    "REOCCUPY_MONITOR": "عودة مع المراقبة",
}


def spatial_weight(distance_km):
    """Hazard concentration around the rupture: exponential falloff, floored
    so distant districts are deprioritised, never zeroed."""
    return max(math.exp(-max(float(distance_km), 0.0) / 75.0), 0.05)


def remaining_hazard_share(days_since, day_offset, horizon=14, p=1.0, c=0.1):
    """Fraction of the horizon's Omori hazard still ahead after day_offset."""
    def integral(a, b):
        if abs(p - 1.0) < 1e-9:
            return math.log((b + c) / (a + c))
        return ((b + c) ** (1 - p) - (a + c) ** (1 - p)) / (1 - p)
    total = integral(days_since, days_since + horizon)
    if total <= 0:
        return 0.0
    return max(integral(days_since + day_offset, days_since + horizon) / total, 0.0)


def gate_for(risk):
    for threshold, gate in GATE_THRESHOLDS:
        if risk >= threshold:
            return gate
    return "REOCCUPY_MONITOR"


def sakan_allocate(districts, p_damaging, days_since, crews=3,
                   buildings_per_crew_day=25, horizon=14, omori_p=1.0,
                   use_decay=True, use_travel=True, fairness_floor=True,
                   travel_coef=0.0002):
    """Schedule inspection crew-days across districts.

    districts: list of dicts with name, distance_km, occupants, fragility
    (0..1), buildings. Returns (schedule, district_results) where schedule is
    a list of {day, district, buildings_done} and district_results carry the
    gate, risk and completion day per district.

    District names must be unique (0.3.0): the name is the district's
    identity on the printed sheet and in the crew schedule, and before
    0.3.0 two districts sharing a name silently collapsed into one
    merged schedule line with summed buildings. Duplicates are refused
    with a named ValueError — rename one (e.g. add its municipality).
    """
    names = [d["name"] for d in districts]
    duplicates = sorted({n for n in names if names.count(n) > 1})
    if duplicates:
        raise ValueError(
            "duplicate district name(s): " + ", ".join(repr(n) for n in duplicates)
            + " — district names must be unique; rename one (e.g. add its "
              "municipality) so crews cannot confuse the two districts")
    state = []
    for d in districts:
        w = spatial_weight(d["distance_km"])
        risk = p_damaging * float(d["fragility"]) * w
        state.append({
            "name": d["name"], "distance_km": float(d["distance_km"]),
            "occupants": float(d.get("occupants", 0)),
            "fragility": float(d["fragility"]),
            "buildings": int(d.get("buildings", 0)),
            "remaining": int(d.get("buildings", 0)),
            "weight": w, "risk": risk, "gate": gate_for(risk),
            "start_day": None, "done_day": None,
        })
    capacity_per_day = max(int(crews), 1) * max(int(buildings_per_crew_day), 1)
    schedule = []
    prev_distance = 0.0
    for day in range(horizon):
        capacity = capacity_per_day
        # Fairness floor (hard pass, not just a bonus): on the first two
        # days, every unstarted high-fragility district gets one crew-day
        # before greedy allocation, capacity permitting. A bonus alone was
        # measured insufficient - a huge near district could still starve
        # a remote fragile one past day 2.
        if fairness_floor and day < 2:
            for s in sorted(state, key=lambda s: -s["fragility"]):
                if capacity <= 0:
                    break
                if s["remaining"] > 0 and s["start_day"] is None and s["fragility"] >= 0.8:
                    done = min(capacity, s["remaining"],
                               max(int(buildings_per_crew_day), 1))
                    s["remaining"] -= done
                    capacity -= done
                    s["start_day"] = day + 1
                    if s["remaining"] == 0:
                        s["done_day"] = day + 1
                    prev_distance = s["distance_km"]
                    schedule.append({"day": day + 1, "district": s["name"],
                                     "buildings_done": done})
        while capacity > 0:
            candidates = [s for s in state if s["remaining"] > 0]
            if not candidates:
                break
            share = remaining_hazard_share(days_since, day, horizon, omori_p) if use_decay else 1.0
            def marginal(s):
                # Value of finishing this district today: occupants protected
                # per building, weighted by fragility, spatial hazard and
                # the hazard share still ahead. Travel is charged in the
                # same units and scaled by the same share - an earlier
                # version left travel unscaled, so as the hazard decayed
                # travel dominated and the schedule degenerated into
                # nearest-first (measured in the policy backtest, fixed).
                value = s["occupants"] * s["fragility"] * s["weight"]
                per_building = value / max(s["buildings"], 1)
                travel = 0.0
                if use_travel:
                    travel = travel_coef * abs(s["distance_km"] - prev_distance) * max(s["occupants"], 1) / max(s["buildings"], 1)
                floor_bonus = 0.0
                if fairness_floor and day < 2 and s["start_day"] is None and s["fragility"] >= 0.8:
                    floor_bonus = per_building  # doubles fragile-unstarted districts early
                return share * (per_building - travel + floor_bonus)
            pick = max(candidates, key=marginal)
            done = min(capacity, pick["remaining"])
            pick["remaining"] -= done
            capacity -= done
            if pick["start_day"] is None:
                pick["start_day"] = day + 1
            if pick["remaining"] == 0 and pick["done_day"] is None:
                pick["done_day"] = day + 1
            prev_distance = pick["distance_km"]
            schedule.append({"day": day + 1, "district": pick["name"], "buildings_done": done})
        if all(s["remaining"] == 0 for s in state):
            break
    for s in state:
        s.pop("remaining", None)
    merged = []
    seen = {}
    for entry in schedule:
        key = (entry["day"], entry["district"])
        if key in seen:
            seen[key]["buildings_done"] += entry["buildings_done"]
        else:
            seen[key] = dict(entry)
            merged.append(seen[key])
    return merged, state
