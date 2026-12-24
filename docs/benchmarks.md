# Benchmarks

All numbers from `scripts/train.py` → `docs/evaluation.json`. Reproduce:
fetch (USGS ComCat, public domain) then train; no network needed for tests.

## Data
- 189,343 catalog events M≥4.5, 2000–2026 (USGS ComCat via FDSN API).
- 890 declustered mainshocks M≥6.5, 2000–2025 (candidate suppressed if
  within 300 km and 90 days of a larger one).
- 4,450 decision rows: days 1/3/7/14/30 × 890 sequences.
- Label: any M≥5.5 within 150 km in the next 14 days. Prevalence 17.3%
  pooled; 25.4% at day 1 falling to 10.9% at day 30.

## Grouped 5-fold leave-sequence-out
| Model | AUC | AP | Brier | Log-loss |
|---|---:|---:|---:|---:|
| GB stumps (shipped) | 0.798 | 0.535 | 0.110 | 0.364 |
| Logistic (from scratch) | 0.794 | 0.551 | 0.109 | 0.362 |
| Adapted Omori–Utsu | 0.789 | 0.538 | 0.122 | 0.508 |
| Plain Omori–Utsu | 0.783 | 0.510 | 0.126 | 0.515 |
| Båth heuristic | 0.694 | — | — | — |
| Climatology by day | 0.602 | 0.224 | 0.140 | 0.451 |

## Per decision day (GB stumps)
| Day | Prevalence | AUC | AP | Brier |
|---:|---:|---:|---:|---:|
| 1 | 0.254 | 0.818 | 0.674 | 0.132 |
| 3 | 0.216 | 0.804 | 0.572 | 0.128 |
| 7 | 0.166 | 0.798 | 0.508 | 0.110 |
| 14 | 0.121 | 0.772 | 0.389 | 0.091 |
| 30 | 0.109 | 0.713 | 0.274 | 0.090 |

Skill decays with decision day — the sequence tells you less about the
next fortnight once it has quietened. Any deployment should weight day-1
to day-7 gates most.

## Temporal holdout (train ≤2018, test ≥2019, 1,065 rows)
GB stumps AUC 0.763 / AP 0.463 / Brier 0.116; logistic 0.766 / 0.493 /
0.112; adapted Omori 0.752 / 0.470 / 0.128. The temporal drop (~0.035 AUC)
is the honest live-skill discount to quote.

## Ablations (grouped AUC)
Full 0.798; no Omori features 0.803; no spatial 0.800; no rate 0.798;
mainshock-only 0.744. The aftershock stream carries the skill; Omori
features help the interpretable expectation output more than the stumps.
Printed because hiding it would overstate the physics features.

## Calibration (out-of-fold)
Lowest bin predicted 0.060 → realised 0.061 (n=2,244); mid bins within
~0.04; top bin 0.840 → 0.879 (n=58). Full table in evaluation.json.

## SAKAN policy backtest
Day-7 decision, 0.25° cells within 150 km, 3 cells/day for 14 days,
145 sequences with a realised M≥5.5 in the window; an event is captured
only if its cell was inspected on an earlier day; weights
`10^(1.5(M−5.5))`.

| Strategy | Captured energy share |
|---|---:|
| **SAKAN** | **0.550** |
| SAKAN no-decay / no-travel | 0.550 / 0.550 |
| Past-count-first | 0.472 |
| Nearest-first (= SAKAN no-kernel) | 0.396 |
| Random | 0.143 |

Limits: exposure proxy is the aftershock spatial kernel, not real
occupancy or fragility — with real district data the occupants/fragility
terms activate. Capture is a proxy for "inspected before the damaging
event", not lives saved; no such claim is made.

## Catalog-extract invariance (0.2.0)
Training features use M≥4.5 events within 300 km; 0.1.0 enforced only the
time window at runtime. Feeding a ≤1000 km extract instead flipped the
reference district's gate (fragility 0.8, 20 km) in 20.7% of 4,450 real
judgements (890 sequences × days 1/3/7/14/30), 0.72% dangerous
downgrades, mean |Δp_upper| 0.0353. 0.2.0 enforces the contract inside
`derive()` (dropped events counted and reported): wide extracts are now
exactly invariant (max Δp = 0.0), contract inputs bit-identical.
Reproduce: `scripts/catalog_extract_benchmark.py` → `docs/catalog-extract.json`.

## Duplicate-identity invariance (0.3.0)
Exact-duplicate aftershock records (merged agency extracts) are
in-contract, so the 0.2.0 filter could not catch them being counted
twice. On the same 4,450 real judgements, concatenating the contract
extract with itself flipped the reference district's gate in 19.8% of
judgements under 0.2.0 (0.36% dangerous downgrades, rest upgrades),
mean |Δp_upper| 0.0502; duplicating only M≥5.5 records flipped 5.9%.
0.3.0 counts exact duplicates once (`dropped_duplicates` reported):
doubled extracts are now exactly invariant (max Δp = 0.0), and zero
natural exact-tuple collisions exist among 102,334 distinct real
events (full precision and example rounding), so no real event is
deleted. Near-duplicates are not merged — declared limit. Duplicate
district names are refused by name instead of collapsing into one
schedule line. Reproduce: `scripts/duplicate_identity_benchmark.py` →
`docs/duplicate-identity.json`.

## What would break these numbers
- A national catalog with lower completeness magnitude is now filtered to
  the M≥4.5 contract before counting (0.2.0); a catalog that is
  *incomplete* at M≥4.5 still biases count features down — recalibrate
  before trusting probabilities there.
- Offshore/subduction sequences dominate the training set; shallow crustal
  sequences under fragile housing (the Arab-world case) are a minority —
  per-region slices are future work, stated plainly.
- Magnitude types in ComCat are heterogeneous (Mw/mb/ml); treated as one
  scale, as operational forecasts also must.
