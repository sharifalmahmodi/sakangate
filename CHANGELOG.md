# Changelog

All notable changes to SakanGate. Semantic versioning; the model JSON and
gate thresholds are part of the public behaviour and only change in minor
releases with the evaluation re-run and printed.

## [0.1.0] - 2026-12-20
- First public release. Damaging-aftershock probability model (gradient
  -boosted stumps from scratch, Platt-calibrated) validated grouped
  leave-sequence-out and temporally on 890 declustered M>=6.5 USGS ComCat
  sequences (2000-2025).
- STAI-corrected Omori-Utsu adaptation measured against plain Omori-Utsu.
- SAKAN crew-allocation algorithm with fairness floor and safety
  odds-inflation kappa calibrated on held-out sequences.
- Arabic RTL re-occupancy sheet; zero-dependency runtime; GitHub Action.
