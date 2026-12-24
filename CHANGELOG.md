# Changelog

All notable changes to SakanGate. Semantic versioning; the model JSON and
gate thresholds are part of the public behaviour and only change in minor
releases with the evaluation re-run and printed.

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
