# Architecture

Zero-dependency runtime (Python ≥3.9 standard library); numpy only in
`scripts/train.py`. The shipped model is one auditable JSON file.

```
input JSON ──► features.derive ──► model.predict_proba ──► safety_upper (κ)
 (mainshock,     21 features +       GB stumps + Platt      odds inflation
  aftershocks,   plain/adapted       calibration
  districts)     Omori expectations
                        │
                        ▼
              allocate.sakan_allocate ──► report.render
              gates + crew schedule       English sheet + Arabic sheet
```

- `src/sakangate/features.py` — feature derivation; future events
  (`days_after > days_since`) are ignored by construction, so a caller can
  pass a live catalog extract without leaking tomorrow into today's gate.
- `src/sakangate/model.py` — stump evaluation + Platt + safety bound.
- `src/sakangate/allocate.py` — SAKAN allocation and gate thresholds.
- `src/sakangate/cli.py` / `report.py` — `assess` command, human + JSON out.
- `scripts/fetch_data.py` — USGS ComCat download (public domain, no key).
- `scripts/train.py` — declustering, grouped/temporal evaluation,
  ablations, policy backtest, κ calibration, model export. Every published
  number originates here and lands in `docs/evaluation.json`.

Design choices: district-level aggregation only (no personal data);
declared thresholds instead of learned costs (a values decision stays
visible); offline-first because post-quake connectivity is exactly what
fails. See `docs/adr/`.
