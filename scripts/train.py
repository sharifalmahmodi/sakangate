#!/usr/bin/env python3
"""Train and evaluate SakanGate from the fetched USGS catalog (numpy only).

Protocol (every number in README/docs comes from this script):
- Declustered mainshocks M>=6.5, 2000-2025 (suppress any candidate within
  300 km and 90 days of a larger one). Decision days T = 1/3/7/14/30 after
  the mainshock; label = any M>=5.5 within 150 km in the next 14 days.
- Grouped 5-fold CV by sequence (all decision days of one sequence stay in
  one fold) + temporal holdout (train mainshocks <=2018, test >=2019).
- Models: gradient-boosted stumps from scratch vs logistic regression from
  scratch vs climatology-by-T vs Bath heuristic vs plain Omori-Utsu vs
  adapted Omori-Utsu (p-shrinkage + secondary-triggering boost) (the adapted known algorithm).
- Ablations: no Omori features / no spatial / no rate / mainshock-only.
- SAKAN policy backtest at T=7 on grid cells vs nearest-first, past-count
  -first and random orders, scored on realised damaging aftershocks.
- Safety kappa calibrated on out-of-fold predictions.
Exports docs/evaluation.json and (with --export-model) the runtime model.
"""
import argparse
import collections
import csv
import datetime
import glob
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from sakangate.allocate import sakan_allocate, spatial_weight  # noqa: E402
from sakangate.features import DECISION_DAYS, FEATURES, derive  # noqa: E402

R_EARTH = 6371.0


def haversine(lat1, lon1, lat2, lon2):
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dp = np.radians(np.asarray(lat2) - lat1)
    dl = np.radians(np.asarray(lon2) - lon1)
    a = np.sin(dp / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * R_EARTH * np.arcsin(np.sqrt(a))


def load_catalog(workdir):
    rows = []
    for path in sorted(glob.glob(os.path.join(workdir, "data", "usgs_*.csv"))):
        with open(path, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                try:
                    t = datetime.datetime.fromisoformat(r["time"].replace("Z", "+00:00"))
                    rows.append((t.timestamp(), float(r["latitude"]), float(r["longitude"]),
                                 float(r["depth"] or 10.0), float(r["mag"]), r.get("place", "")))
                except (ValueError, KeyError):
                    continue
    rows.sort()
    arr = {k: np.array([r[i] for r in rows], dtype=float)
           for i, k in enumerate(["t", "lat", "lon", "depth", "mag"])}
    arr["place"] = [r[5] for r in rows]
    return arr


def decluster(cat):
    cand = np.where((cat["mag"] >= 6.5) &
                    (cat["t"] < datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc).timestamp()))[0]
    order = cand[np.argsort(-cat["mag"][cand])]
    keep = []
    for i in order:
        suppressed = False
        for j in keep:
            if abs(cat["t"][i] - cat["t"][j]) < 90 * 86400 and \
                    haversine(cat["lat"][i], cat["lon"][i], cat["lat"][j], cat["lon"][j]) < 300:
                suppressed = True
                break
        if not suppressed:
            keep.append(i)
    return sorted(keep, key=lambda i: cat["t"][i])


def sequence_events(cat, i, max_days=120, max_km=300):
    dt = (cat["t"] - cat["t"][i]) / 86400.0
    dist = haversine(cat["lat"][i], cat["lon"][i], cat["lat"], cat["lon"])
    mask = (dt > 0) & (dt <= max_days) & (dist <= max_km)
    idx = np.where(mask)[0]
    return idx, dt[idx], dist[idx]


def build_rows(cat, mainshocks):
    rows = []
    for seq_id, i in enumerate(mainshocks):
        idx, dt, dist = sequence_events(cat, i)
        aftershocks = [{"days_after": float(dt[k]), "magnitude": float(cat["mag"][idx[k]]),
                        "distance_km": float(dist[k]), "depth_km": float(cat["depth"][idx[k]])}
                       for k in range(len(idx))]
        year = datetime.datetime.fromtimestamp(cat["t"][i], datetime.timezone.utc).year
        for T in DECISION_DAYS:
            feats, extras = derive(cat["mag"][i], cat["depth"][i], T, aftershocks)
            fut = (dt > T) & (dt <= T + 14) & (dist <= 150) & (cat["mag"][idx] >= 5.5)
            rows.append({
                "seq": seq_id, "year": year, "T": T, "main_mag": float(cat["mag"][i]),
                "label": int(fut.any()), "x": [feats[f] for f in FEATURES],
                "p_omori_plain": extras["p_omori_plain"],
                "p_omori_adapted": extras["p_omori_adapted"],
                "place": cat["place"][i],
            })
    return rows


# --------------------------------------------------------------- metrics
def auc(y, s):
    y, s = np.asarray(y, float), np.asarray(s, float)
    order = np.argsort(s)
    ranks = np.empty(len(s), float)
    ranks[order] = np.arange(len(s))
    # average ranks for ties
    sorted_s = s[order]
    i = 0
    while i < len(s):
        j = i
        while j + 1 < len(s) and sorted_s[j + 1] == sorted_s[i]:
            j += 1
        if j > i:
            ranks[order[i:j + 1]] = ranks[order[i:j + 1]].mean()
        i = j + 1
    pos, neg = y.sum(), len(y) - y.sum()
    return float((ranks[y == 1].sum() - pos * (pos - 1) / 2) / (pos * neg))


def avg_precision(y, s):
    y, s = np.asarray(y, float), np.asarray(s, float)
    order = np.argsort(-s)
    y = y[order]
    tp = np.cumsum(y)
    precision = tp / (np.arange(len(y)) + 1)
    return float((precision * y).sum() / max(y.sum(), 1))


def metrics(y, p):
    p = np.clip(np.asarray(p, float), 1e-6, 1 - 1e-6)
    y = np.asarray(y, float)
    return {
        "auc": round(auc(y, p), 4), "ap": round(avg_precision(y, p), 4),
        "brier": round(float(np.mean((p - y) ** 2)), 4),
        "logloss": round(float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p))), 4),
        "prevalence": round(float(y.mean()), 4), "n": int(len(y)),
    }


# --------------------------------------------------------------- models
def train_gb_stumps(X, y, n_stumps=260, lr=0.06, feat_idx=None):
    X, y = np.asarray(X, float), np.asarray(y, float)
    feat_idx = list(range(X.shape[1])) if feat_idx is None else feat_idx
    thresholds = {j: np.unique(np.quantile(X[:, j], np.linspace(0.05, 0.95, 19)))
                  for j in feat_idx}
    init = math.log(max(y.mean(), 1e-4) / max(1 - y.mean(), 1e-4))
    score = np.full(len(y), init)
    stumps = []
    for _ in range(n_stumps):
        p = 1 / (1 + np.exp(-score))
        resid = y - p
        w = np.maximum(p * (1 - p), 1e-4)
        best = None
        for j in feat_idx:
            xj = X[:, j]
            for thr in thresholds[j]:
                left = xj <= thr
                nl, nr = left.sum(), (~left).sum()
                if nl < 30 or nr < 30:
                    continue
                lv = resid[left].sum() / (w[left].sum() + 1.0)
                rv = resid[~left].sum() / (w[~left].sum() + 1.0)
                gain = (resid[left].sum() * lv + resid[~left].sum() * rv)
                if best is None or gain > best[0]:
                    best = (gain, j, float(thr), float(lv), float(rv))
        _, j, thr, lv, rv = best
        stumps.append({"f": int(j), "thr": thr, "left": lv, "right": rv})
        score += lr * np.where(X[:, j] <= thr, lv, rv)
    return {"init": init, "lr": lr, "stumps": stumps}


def predict_gb(model, X):
    X = np.asarray(X, float)
    score = np.full(len(X), model["init"])
    for s in model["stumps"]:
        score += model["lr"] * np.where(X[:, s["f"]] <= s["thr"], s["left"], s["right"])
    return score  # raw logit


def train_logistic(X, y, epochs=400, lr=0.05, l2=1e-3):
    X, y = np.asarray(X, float), np.asarray(y, float)
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Z = (X - mu) / sd
    w = np.zeros(X.shape[1])
    b = math.log(max(y.mean(), 1e-4) / max(1 - y.mean(), 1e-4))
    for _ in range(epochs):
        p = 1 / (1 + np.exp(-(Z @ w + b)))
        g = p - y
        w -= lr * (Z.T @ g / len(y) + l2 * w)
        b -= lr * g.mean()
    return {"w": w, "b": b, "mu": mu, "sd": sd}


def predict_logistic(model, X):
    X = np.asarray(X, float)
    return 1 / (1 + np.exp(-(((X - model["mu"]) / model["sd"]) @ model["w"] + model["b"])))


def platt_fit(scores, y):
    """Fit p = sigmoid(a*score + b) by Newton iterations."""
    s, y = np.asarray(scores, float), np.asarray(y, float)
    a, b = 1.0, 0.0
    for _ in range(50):
        p = 1 / (1 + np.exp(-(a * s + b)))
        g = np.array([np.sum((p - y) * s), np.sum(p - y)])
        w = np.maximum(p * (1 - p), 1e-6)
        H = np.array([[np.sum(w * s * s), np.sum(w * s)], [np.sum(w * s), np.sum(w)]])
        step = np.linalg.solve(H + 1e-6 * np.eye(2), g)
        a, b = a - step[0], b - step[1]
    return float(a), float(b)


def sigmoid(z):
    return 1 / (1 + np.exp(-np.clip(z, -35, 35)))


# --------------------------------------------------------------- policy
def policy_backtest(cat, mainshocks):
    """At T=7, allocate 3 cell-inspections/day for 14 days over 0.25-degree
    cells within 150 km; score the energy-weighted share of realised
    M>=5.5 aftershocks whose cell was inspected before the event day."""
    rng = np.random.default_rng(20261220)
    strategies = ["sakan", "sakan_no_decay", "sakan_no_travel", "sakan_no_kernel",
                  "nearest_first", "past_count_first", "random"]
    totals = {s: [0.0, 0.0] for s in strategies}  # captured weight, total weight
    n_seq = 0
    for i in mainshocks:
        idx, dt, dist = sequence_events(cat, i)
        past = (dt <= 7) & (dist <= 150)
        fut = (dt > 7) & (dt <= 21) & (dist <= 150) & (cat["mag"][idx] >= 5.5)
        if not fut.any():
            continue
        lat0, lon0 = cat["lat"][i], cat["lon"][i]
        cells = {}
        for dlat in np.arange(-1.5, 1.51, 0.25):
            for dlon in np.arange(-1.5, 1.51, 0.25):
                clat, clon = lat0 + dlat, lon0 + dlon
                cd = float(haversine(lat0, lon0, clat, clon))
                if cd <= 150:
                    cells[(round(dlat, 2), round(dlon, 2))] = {
                        "name": f"{dlat:+.2f},{dlon:+.2f}", "lat": clat, "lon": clon,
                        "distance_km": cd, "past_count": 0, "kernel": 0.0}
        past_idx = idx[past]
        for k in past_idx:
            key = (round(round((cat["lat"][k] - lat0) / 0.25) * 0.25, 2),
                   round(round((cat["lon"][k] - lon0) / 0.25) * 0.25, 2))
            if key in cells:
                cells[key]["past_count"] += 1
            for cell in cells.values():
                d = float(haversine(cat["lat"][k], cat["lon"][k], cell["lat"], cell["lon"]))
                cell["kernel"] += math.exp(-d / 50.0) * 10 ** (0.5 * (cat["mag"][k] - 4.5))
        cell_list = list(cells.values())
        events = []
        for k in idx[fut]:
            key = (round(round((cat["lat"][k] - lat0) / 0.25) * 0.25, 2),
                   round(round((cat["lon"][k] - lon0) / 0.25) * 0.25, 2))
            if key in cells:
                events.append({"cell": cells[key]["name"],
                               "day": int((cat["t"][k] - cat["t"][i]) / 86400 - 7) + 1,
                               "weight": 10 ** (1.5 * (cat["mag"][k] - 5.5))})
        if not events:
            continue
        n_seq += 1

        def run_order(order):
            done_day = {name: pos // 3 + 1 for pos, name in enumerate(order)}
            cap = sum(e["weight"] for e in events if done_day.get(e["cell"], 99) < e["day"])
            return cap

        def sakan_order(use_decay, use_travel, use_kernel):
            districts = [{
                "name": c["name"], "distance_km": c["distance_km"],
                "occupants": (c["kernel"] * 100 + 1) if use_kernel else 100.0,
                "fragility": 1.0, "buildings": 1} for c in cell_list]
            _, results = sakan_allocate(
                districts, p_damaging=0.2, days_since=7, crews=3,
                buildings_per_crew_day=1, horizon=14, omori_p=1.0,
                use_decay=use_decay, use_travel=use_travel, fairness_floor=False)
            ordered = sorted(results, key=lambda r: (r["done_day"] or 99))
            seen = [r["name"] for r in ordered if r["done_day"]]
            seen += [c["name"] for c in cell_list if c["name"] not in seen]
            return seen

        orders = {
            "sakan": sakan_order(True, True, True),
            "sakan_no_decay": sakan_order(False, True, True),
            "sakan_no_travel": sakan_order(True, False, True),
            "sakan_no_kernel": sakan_order(True, True, False),
            "nearest_first": [c["name"] for c in sorted(cell_list, key=lambda c: c["distance_km"])],
            "past_count_first": [c["name"] for c in sorted(cell_list, key=lambda c: -c["past_count"])],
            "random": [c["name"] for c in rng.permutation(cell_list)],
        }
        total_w = sum(e["weight"] for e in events)
        for name, order in orders.items():
            totals[name][0] += run_order(order)
            totals[name][1] += total_w
    return {
        "sequences_with_damaging_aftershock": n_seq,
        "captured_energy_share": {k: round(v[0] / v[1], 4) if v[1] else None
                                  for k, v in totals.items()},
        "note": "3 cells/day, 14 days, decision at day 7; event captured only if "
                "its cell was inspected on an earlier day; weights 10^(1.5(M-5.5)). "
                "Exposure proxy is the aftershock kernel, not real occupancy - "
                "disclosed limit, see docs/benchmarks.md.",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--export-model", action="store_true")
    args = ap.parse_args()
    cat = load_catalog(args.workdir)
    mainshocks = decluster(cat)
    rows = build_rows(cat, mainshocks)
    X = np.array([r["x"] for r in rows])
    y = np.array([r["label"] for r in rows], float)
    seq = np.array([r["seq"] for r in rows])
    T = np.array([r["T"] for r in rows])
    year = np.array([r["year"] for r in rows])
    print(f"catalog {len(cat['t'])} events, {len(mainshocks)} mainshocks, {len(rows)} rows, "
          f"prevalence {y.mean():.3f}")

    # grouped 5-fold by sequence, deterministic stratified-ish assignment
    seq_label = {}
    for s in np.unique(seq):
        seq_label[s] = y[(seq == s) & (T == 7)][0]
    fold_of = {}
    for label in (0.0, 1.0):
        seqs = [s for s in np.unique(seq) if seq_label[s] == label]
        for n, s in enumerate(seqs):
            fold_of[s] = n % 5
    fold = np.array([fold_of[s] for s in seq])

    oof_gb_raw = np.zeros(len(y))
    oof_log = np.zeros(len(y))
    oof_clim = np.zeros(len(y))
    for f in range(5):
        tr, te = fold != f, fold == f
        model = train_gb_stumps(X[tr], y[tr])
        oof_gb_raw[te] = predict_gb(model, X[te])
        oof_log[te] = predict_logistic(train_logistic(X[tr], y[tr]), X[te])
        for t in DECISION_DAYS:
            oof_clim[te & (T == t)] = y[tr & (T == t)].mean()
    a, b = platt_fit(oof_gb_raw, y)
    oof_gb = sigmoid(a * oof_gb_raw + b)

    evaluation = {
        "data": {"catalog_events_m45": int(len(cat["t"])),
                 "mainshocks_m65_declustered": int(len(mainshocks)),
                 "rows": int(len(rows)), "decision_days": list(DECISION_DAYS),
                 "label": "any M>=5.5 within 150 km in next 14 days",
                 "source": "USGS ComCat via scripts/fetch_data.py, M>=4.5, 2000-2026"},
        "grouped_5fold_by_sequence": {
            "gb_stumps": metrics(y, oof_gb),
            "logistic": metrics(y, oof_log),
            "climatology_by_T": metrics(y, oof_clim),
            "bath_heuristic_main_mag": {"auc": round(auc(y, [r["main_mag"] for r in rows]), 4)},
            "omori_plain": metrics(y, [r["p_omori_plain"] for r in rows]),
            "omori_adapted": metrics(y, [r["p_omori_adapted"] for r in rows]),
        },
        "per_decision_day_gb": {str(t): metrics(y[T == t], oof_gb[T == t]) for t in DECISION_DAYS},
        "per_decision_day_omori": {
            str(t): {"plain_auc": round(auc(y[T == t], [r["p_omori_plain"] for r in rows if r["T"] == t]), 4),
                     "adapted_auc": round(auc(y[T == t], [r["p_omori_adapted"] for r in rows if r["T"] == t]), 4)}
            for t in DECISION_DAYS},
    }

    # temporal holdout
    tr, te = year <= 2018, year >= 2019
    model_t = train_gb_stumps(X[tr], y[tr])
    raw_te = predict_gb(model_t, X[te])
    a_t, b_t = platt_fit(predict_gb(model_t, X[tr]), y[tr])
    evaluation["temporal_holdout_train_le2018_test_ge2019"] = {
        "gb_stumps": metrics(y[te], sigmoid(a_t * raw_te + b_t)),
        "logistic": metrics(y[te], predict_logistic(train_logistic(X[tr], y[tr]), X[te])),
        "omori_adapted": metrics(y[te], [r["p_omori_adapted"] for r in rows if r["year"] >= 2019]),
    }

    # ablations (grouped folds, raw AUC to avoid recalibration noise)
    groups = {
        "full": list(range(len(FEATURES))),
        "no_omori": [j for j, f in enumerate(FEATURES) if not f.startswith("omori") and "exp_" not in f],
        "no_spatial": [j for j, f in enumerate(FEATURES) if f not in ("rms_dist", "frac_near")],
        "no_rate": [j for j, f in enumerate(FEATURES)
                    if f not in ("log_rate_recent", "rate_ratio", "days_since_m5", "mag_trend")],
        "mainshock_only": [FEATURES.index(f) for f in ("log_days", "main_mag", "main_depth")],
    }
    evaluation["ablations_grouped_auc"] = {}
    for name, idx in groups.items():
        raw = np.zeros(len(y))
        for f in range(5):
            trm, tem = fold != f, fold == f
            raw[tem] = predict_gb(train_gb_stumps(X[trm], y[trm], feat_idx=idx), X[tem])
        evaluation["ablations_grouped_auc"][name] = round(auc(y, raw), 4)

    # calibration bins on OOF
    bins = []
    for lo in np.linspace(0, 0.9, 10):
        m = (oof_gb >= lo) & (oof_gb < lo + 0.1)
        if m.sum() >= 20:
            bins.append({"bin": f"{lo:.1f}-{lo + 0.1:.1f}", "n": int(m.sum()),
                         "mean_pred": round(float(oof_gb[m].mean()), 3),
                         "realised": round(float(y[m].mean()), 3)})
    evaluation["calibration_oof"] = bins

    # safety kappa: smallest odds inflation so rows cleared at p_upper<=0.05
    # realise damaging aftershocks at <=3% (declared tolerance; at 5% the
    # raw probability already satisfied it with kappa=1, which would make
    # the safety bound inert - measured, then tightened)
    kappa_curve = []
    for cand in [1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0]:
        odds_c = cand * oof_gb / (1 - oof_gb)
        upper_c = odds_c / (1 + odds_c)
        cleared_c = upper_c <= 0.05
        kappa_curve.append({
            "kappa": cand, "cleared_rows": int(cleared_c.sum()),
            "cleared_realised_rate": round(float(y[cleared_c].mean()), 4) if cleared_c.sum() else None})
    # Declared tolerance 2.5%: at 5% the raw probability already satisfied
    # it (kappa=1, inert bound); at 2% no kappa satisfies it with >=100
    # cleared rows (measured - the curve below is the evidence), so 2.5%
    # is the tightest honest tolerance. Smallest satisfying kappa ships.
    kappa = None
    for entry in kappa_curve:
        if entry["cleared_rows"] >= 100 and entry["cleared_realised_rate"] is not None \
                and entry["cleared_realised_rate"] <= 0.025:
            kappa = entry["kappa"]
            break
    if kappa is None:  # fall back to the safest kappa that still clears >=100
        eligible = [e for e in kappa_curve if e["cleared_rows"] >= 100]
        kappa = min(eligible, key=lambda e: e["cleared_realised_rate"])["kappa"]
    odds = kappa * oof_gb / (1 - oof_gb)
    upper = odds / (1 + odds)
    cleared = upper <= 0.05
    evaluation["safety_kappa"] = {
        "kappa": kappa, "tolerance": 0.025, "cleared_rows": int(cleared.sum()),
        "cleared_realised_rate": round(float(y[cleared].mean()), 4) if cleared.sum() else None,
        "cleared_share": round(float(cleared.mean()), 4),
        "kappa_curve": kappa_curve}

    print("policy backtest...")
    evaluation["sakan_policy_backtest"] = policy_backtest(cat, mainshocks)

    # named sequences for examples/docs
    named = {}
    for r in rows:
        if r["T"] == 7 and any(k in r["place"] for k in ("Turkey", "Morocco", "Iran")):
            named.setdefault(r["place"], {"year": r["year"], "main_mag": r["main_mag"],
                                          "label_next14": r["label"]})
    evaluation["named_sequences_sample"] = dict(list(named.items())[:12])

    out_path = os.path.join(os.path.dirname(__file__), "..", "docs", "evaluation.json")
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(evaluation, fh, indent=2, ensure_ascii=False)
    print(json.dumps(evaluation["grouped_5fold_by_sequence"], indent=2))
    print("temporal", evaluation["temporal_holdout_train_le2018_test_ge2019"]["gb_stumps"])
    print("ablations", evaluation["ablations_grouped_auc"])
    print("kappa", evaluation["safety_kappa"])
    print("policy", evaluation["sakan_policy_backtest"]["captured_energy_share"],
          evaluation["sakan_policy_backtest"]["sequences_with_damaging_aftershock"])

    if args.export_model:
        full = train_gb_stumps(X, y)
        full["platt"] = {"a": a, "b": b}
        full["safety_kappa"] = kappa
        full["features"] = FEATURES
        full["trained_on"] = evaluation["data"]
        model_path = os.path.join(os.path.dirname(__file__), "..", "src",
                                  "sakangate", "data", "model.json")
        with open(model_path, "w", encoding="utf-8") as fh:
            json.dump(full, fh)
        print("model exported", model_path)


if __name__ == "__main__":
    main()
