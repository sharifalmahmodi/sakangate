# Changelog

All notable changes to SakanGate. Semantic versioning; the model JSON and
gate thresholds are part of the public behaviour and only change in minor
releases with the evaluation re-run and printed.

## [0.5.0] - 2026-12-26
- Input contract: the assessment payload is validated whole before scoring
  and refused by field name (mainshock/aftershock/district types and wide
  physical ranges, fragility 0-1, whole-number crews/buildings, real
  YYYY-MM-DD date, non-empty districts, unknown/misspelled keys refused;
  `_`-prefixed keys remain metadata). Measured live on unmodified 0.4.0
  with 42 one-field corruptions of the real Turkey 2023 day-7 example
  (clean p_upper 0.5926, reference DO_NOT_REOCCUPY): 37/42 scored
  silently, 13 harmful (fragility -0.5 -> REOCCUPY_MONITOR; typo key
  'district' or empty/missing districts -> empty sheet exit 0; crews
  0/-2/true -> 1 crew, schedule 3360 -> 560; days_since 9999 ->
  p_upper 0.1203 gate downgraded; magnitude true scored as M1.0),
  5 unnamed crashes. After: 42/42 refused by field name, clean example
  identical, CLI file/JSON errors exit 2 named instead of traceback.
  Residuals declared: aftershocks after days_since excluded by design;
  in-range-but-wrong values undetectable. Headline LOSO unchanged, not
  re-run. scripts/input_contract_benchmark.py + docs/input-contract.json;
  4 new tests (35 total).

## [0.4.0] - 2026-12-25
- Artifact contract: model.json is validated whole on load (and when a
  model dict is passed to predict_proba/safety_upper) and refused by field
  name; embedded sha256 catches schema-valid-but-wrong values. Before,
  nothing was validated and a missing safety_kappa silently defaulted to
  1.0, removing the safety inflation. Measured on the real Turkey 2023
  day-7 example (clean p_upper 0.5926, reference district DO_NOT_REOCCUPY)
  with 26 one-field mutations, legacy = labelled 0.3.0 reproduction:
  23/26 silently scored, 9 harmful (p_upper drop >=0.1 or gate downgrade;
  init=-20 -> 0.0000 REOCCUPY_MONITOR, kappa=0.5 -> 0.3265, kappa NaN ->
  NaN gate REOCCUPY_MONITOR), 3 unnamed crashes. After: 26/26 refused
  (schema 23, sha256 3; neither claimed to do the other's job). Sheet now
  carries the model fingerprint and a valid-for date (or an explicit
  "date not supplied" warning); CLI exit 3 on a refused artifact. Clean
  example p/p_upper identical; headline LOSO unchanged, not re-run.
  scripts/artifact_integrity_benchmark.py + docs/artifact-integrity.json;
  6 new tests (31 total).

## [0.3.0] - 2026-12-24
- Identity contract: derive() now counts exact-duplicate aftershock
  records (identical days_after/magnitude/distance_km/depth_km tuples,
  as produced by merging two agency extracts) once, not twice; dropped
  duplicates are counted in extras/assess output and printed on the
  sheet. Measured on 4,450 real judgements (890 declustered sequences x
  days 1/3/7/14/30, contract extract concatenated with itself, reference
  district fragility 0.8 at 20 km): 0.2.0 gate flips 19.8%, dangerous
  downgrades 0.36%, mean |dp_upper| 0.0502 (p95 0.1552, max 0.2924);
  duplicating only M>=5.5 records flipped 5.9%. After: exact invariance
  (max dp = 0.0); guardrail found zero natural exact-tuple collisions
  among 102,334 distinct real events at full precision and at example
  rounding. Near-duplicates are deliberately not merged (declared
  limit). Duplicate district names, which silently collapsed into one
  merged crew-schedule line, are now refused with a named ValueError
  (CLI exit 2). Valid inputs are bit-identical (examples unchanged
  except the new dropped_duplicates: 0 field); model, thresholds and
  headline evaluation unchanged.
  scripts/duplicate_identity_benchmark.py + docs/duplicate-identity.json;
  7 new tests (25 total).

## [0.2.0] - 2026-12-24
- Catalog-extract invariance: derive() now enforces the training catalog
  contract (M>=4.5 within 300 km) at runtime. In 0.1.0 only the time
  window was enforced, so a wider regional extract silently skewed every
  count/rate/boost feature. Measured on 4,450 real judgements (890
  declustered sequences x days 1/3/7/14/30, <=1000 km vs <=300 km extract,
  reference district fragility 0.8 at 20 km): gate flips 20.7%, dangerous
  downgrades 0.72%, mean |dp_upper| 0.0353 (p95 0.1293, max 0.4997).
  After: exact invariance (max dp = 0.0); dropped far/small events are
  counted in extras/assess output and printed on the sheet. Contract
  inputs are bit-identical (examples unchanged); model, thresholds and
  headline evaluation unchanged. scripts/catalog_extract_benchmark.py +
  docs/catalog-extract.json; 3 new tests (18 total).

## [0.1.0] - 2026-12-20
- First public release. Damaging-aftershock probability model (gradient
  -boosted stumps from scratch, Platt-calibrated) validated grouped
  leave-sequence-out and temporally on 890 declustered M>=6.5 USGS ComCat
  sequences (2000-2025).
- STAI-corrected Omori-Utsu adaptation measured against plain Omori-Utsu.
- SAKAN crew-allocation algorithm with fairness floor and safety
  odds-inflation kappa calibrated on held-out sequences.
- Arabic RTL re-occupancy sheet; zero-dependency runtime; GitHub Action.
