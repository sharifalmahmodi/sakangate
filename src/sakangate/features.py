"""Feature derivation for SakanGate.

Inputs are a mainshock description plus the aftershocks observed so far
(days_after, magnitude, distance_km, depth_km). Everything is derived with
the standard library only so the runtime stays zero-dependency and auditable.

Adapted known algorithm: Omori-Utsu aftershock decay R(t)=K/(t+c)^p
(Omori 1894; Utsu 1961), fitted per sequence by grid search on the Poisson
point-process log-likelihood. The adaptation has three measured parts:
(1) empirical-Bayes shrinkage of the decay exponent p toward the generic
p=1 with prior weight 20 events (per-sequence p is noisy when few
aftershocks have been seen); (2) an ETAS-lite secondary-triggering boost:
each M>=5.5 aftershock already seen raises the expected count by
0.3 * 10^(0.5(M-5.5)) / (1 + age_days), because large aftershocks spawn
their own sub-sequences that a single Omori term misses; (3) a 0.8
expectation scale (the raw Poisson expectation overstates the realised
rate). A short-time-incompleteness (STAI) variant fitting only M>=5.0 was
tried first and measured worse on ComCat, so it was rejected - see
docs/algorithms.md for the full variant table. scripts/train.py measures
plain vs adapted on held-out sequences.
"""
import math

FEATURES = [
    "log_days", "main_mag", "main_depth", "log_n45", "log_n50", "log_n55",
    "max_aft", "bath_gap", "log_rate_recent", "rate_ratio", "b_value",
    "mean_aft_depth", "rms_dist", "frac_near", "days_since_m5",
    "omori_p_plain", "log_exp_plain", "omori_p_adapted", "log_exp_adapted",
    "log_energy", "mag_trend",
]
DECISION_DAYS = (1, 3, 7, 14, 30)
HORIZON_DAYS = 14
DAMAGING_MAG = 5.5
RADIUS_KM = 150.0
# Training catalog contract (scripts/train.py + fetch_data.py): features
# were built from USGS ComCat M>=4.5 events within 300 km of the mainshock.
# derive() enforces the same contract at runtime (0.2.0): before that, a
# wider regional extract silently skewed every count/rate/boost feature —
# measured gate flips in 20.7% of 4,450 real judgements, 0.72% of them
# dangerous downgrades (docs/catalog-extract.json).
CONTRACT_RADIUS_KM = 300.0
CONTRACT_MIN_MAG = 4.5
# Identity contract (0.3.0): exact-duplicate aftershock records — the
# same (days_after, magnitude, distance_km, depth_km) tuple supplied
# twice, as happens when catalog extracts from two agencies are merged
# or an updated extract is re-appended — are counted once, not twice.
# Duplicates are in-contract (M>=4.5, <=300 km), so the 0.2.0 contract
# filter cannot catch them; measured effect in docs/duplicate-identity.json.
# Near-duplicates (same event, slightly different magnitude/location
# from another agency) are NOT merged: fuzzy matching could delete real
# distinct events, so that remains the operator's deduplication job.


def _omori_fit(times, horizon_start, horizon_end):
    """Grid-fit Omori-Utsu (p, c) with K matched to the observed count.

    Returns (p, c, expected_count_in_horizon). With no events, returns the
    generic p=1.0 decay and a zero expectation.
    """
    ts = sorted(t for t in times if t > 0)
    if not ts:
        return 1.0, 0.1, 0.0
    t_end = max(horizon_start, ts[-1])
    best = None
    for p in (0.6, 0.8, 0.9, 1.0, 1.1, 1.25, 1.4, 1.6):
        for c in (0.01, 0.05, 0.1, 0.5, 1.0):
            def integral(a, b, p=p, c=c):
                if abs(p - 1.0) < 1e-9:
                    return math.log((b + c) / (a + c))
                return ((b + c) ** (1 - p) - (a + c) ** (1 - p)) / (1 - p)
            denom = integral(0.0, t_end)
            if denom <= 0:
                continue
            k = len(ts) / denom
            ll = sum(math.log(k) - p * math.log(t + c) for t in ts) - k * denom
            if best is None or ll > best[0]:
                best = (ll, p, c, k * integral(horizon_start, horizon_end))
    _, p, c, expected = best
    return p, c, expected


def _b_value(mags, m_min):
    """Aki (1965) maximum-likelihood Gutenberg-Richter b-value, capped."""
    sel = [m for m in mags if m >= m_min]
    if len(sel) < 5:
        return 1.0
    mean = sum(sel) / len(sel)
    if mean <= m_min:
        return 1.0
    b = math.log10(math.e) / (mean - (m_min - 0.05))
    return min(1.4, max(0.6, b))


def derive(main_mag, main_depth, days_since, aftershocks, enforce_contract=True,
           dedupe=True):
    """aftershocks: iterable of dicts with days_after/magnitude/distance_km/depth_km.

    Only events with 0 < days_after <= days_since are used, so a caller can
    pass a longer list without leaking the future into the decision. With
    enforce_contract (default, 0.2.0) the training catalog contract is also
    applied — magnitude >= 4.5 and distance_km <= 300 (a missing distance
    keeps the declared 75 km default) — so the result is invariant to how
    wide or deep the caller's catalog extract is. With dedupe (default,
    0.3.0) exact-duplicate records — identical (days_after, magnitude,
    distance_km, depth_km) tuples, declared defaults applied — are then
    counted once, so merging two identical agency extracts cannot
    double-count every event. Dropped counts are reported in extras.
    enforce_contract=False reproduces 0.1.0 and dedupe=False reproduces
    0.2.0; both exist only so the benchmark scripts can re-measure the
    old behaviour — do not use them for decisions.
    """
    T = max(float(days_since), 0.05)
    timed = [a for a in aftershocks if 0 < float(a["days_after"]) <= T]
    dropped_far = dropped_small = dropped_duplicates = 0
    if enforce_contract:
        ev = []
        for a in timed:
            if float(a["magnitude"]) < CONTRACT_MIN_MAG:
                dropped_small += 1
            elif float(a.get("distance_km", 75.0)) > CONTRACT_RADIUS_KM:
                dropped_far += 1
            else:
                ev.append(a)
    else:
        ev = timed
    if dedupe:
        seen = set()
        unique = []
        for a in ev:
            key = (float(a["days_after"]), float(a["magnitude"]),
                   float(a.get("distance_km", 75.0)),
                   float(a.get("depth_km", 10.0)))
            if key in seen:
                dropped_duplicates += 1
            else:
                seen.add(key)
                unique.append(a)
        ev = unique
    mags = [float(a["magnitude"]) for a in ev]
    dists = [float(a.get("distance_km", 75.0)) for a in ev]
    n45 = sum(1 for m in mags if m >= 4.5)
    n50 = sum(1 for m in mags if m >= 5.0)
    n55 = sum(1 for m in mags if m >= 5.5)
    max_aft = max(mags) if mags else 4.4
    recent_w = min(T, 7.0)
    recent = sum(1 for a in ev if float(a["days_after"]) > T - recent_w)
    early = max(len(ev) - recent, 0)
    rate_recent = recent / recent_w
    rate_early = early / max(T - recent_w, 0.05) if T > recent_w else rate_recent
    b = _b_value(mags, 4.5)
    frac_near = (sum(1 for d in dists if d <= RADIUS_KM) / len(dists)) if dists else 0.5
    m5_times = [float(a["days_after"]) for a in ev if float(a["magnitude"]) >= 5.0]
    days_since_m5 = T - max(m5_times) if m5_times else T
    # Plain Omori on the M>=4.5 stream, GR-scaled to M>=5.5.
    t45 = [float(a["days_after"]) for a in ev if float(a["magnitude"]) >= 4.5]
    p_plain, _, exp45 = _omori_fit(t45, T, T + HORIZON_DAYS)
    exp_plain = exp45 * (10 ** (-b * (DAMAGING_MAG - 4.5))) * max(frac_near, 0.05)
    # Adapted Omori: p-shrinkage + secondary-triggering boost + 0.8 scale.
    n45_count = len(t45)
    p_ad = (n45_count * p_plain + 20.0 * 1.0) / (n45_count + 20.0) if n45_count else 1.0
    c_plain = 0.1
    def _integral(a, b, p=p_ad, c=c_plain):
        if abs(p - 1.0) < 1e-9:
            return math.log((b + c) / (a + c))
        return ((b + c) ** (1 - p) - (a + c) ** (1 - p)) / (1 - p)
    if n45_count:
        k_ad = n45_count / _integral(0.0, T)
        exp_shrunk = k_ad * _integral(T, T + HORIZON_DAYS) * (10 ** (-b * (DAMAGING_MAG - 4.5))) * max(frac_near, 0.05)
    else:
        exp_shrunk = 0.0
    boost = 1.0 + 0.3 * sum(
        10 ** (0.5 * (float(a["magnitude"]) - DAMAGING_MAG)) / (1.0 + (T - float(a["days_after"])))
        for a in ev if float(a["magnitude"]) >= DAMAGING_MAG)
    exp_adapted = 0.8 * exp_shrunk * boost
    energy = sum(10 ** (1.5 * (m - 4.5)) for m in mags)
    half = T / 2.0
    m_recent = [float(a["magnitude"]) for a in ev if float(a["days_after"]) > half]
    m_early = [float(a["magnitude"]) for a in ev if float(a["days_after"]) <= half]
    mag_trend = (sum(m_recent) / len(m_recent) - sum(m_early) / len(m_early)) if m_recent and m_early else 0.0
    feats = {
        "log_days": math.log1p(T),
        "main_mag": float(main_mag),
        "main_depth": min(float(main_depth), 300.0),
        "log_n45": math.log1p(n45),
        "log_n50": math.log1p(n50),
        "log_n55": math.log1p(n55),
        "max_aft": max_aft,
        "bath_gap": float(main_mag) - max_aft,
        "log_rate_recent": math.log1p(rate_recent),
        "rate_ratio": min(rate_recent / max(rate_early, 0.01), 10.0),
        "b_value": b,
        "mean_aft_depth": (sum(float(a.get("depth_km", 10.0)) for a in ev) / len(ev)) if ev else 10.0,
        "rms_dist": math.sqrt(sum(d * d for d in dists) / len(dists)) if dists else 75.0,
        "frac_near": frac_near,
        "days_since_m5": min(days_since_m5, 60.0),
        "omori_p_plain": p_plain,
        "log_exp_plain": math.log1p(exp_plain),
        "omori_p_adapted": p_ad,
        "log_exp_adapted": math.log1p(exp_adapted),
        "log_energy": math.log1p(energy),
        "mag_trend": mag_trend,
    }
    extras = {
        "n_aftershocks": len(ev), "n45": n45, "n50": n50, "n55": n55,
        "dropped_far": dropped_far, "dropped_small": dropped_small,
        "dropped_duplicates": dropped_duplicates,
        "max_aft": max_aft, "expected_damaging_plain": exp_plain,
        "expected_damaging_adapted": exp_adapted,
        "p_omori_plain": 1.0 - math.exp(-exp_plain),
        "p_omori_adapted": 1.0 - math.exp(-exp_adapted),
        "omori_p": p_ad,
    }
    return feats, extras
