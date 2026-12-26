# SakanGate — aftershock-window re-occupancy & inspection-crew gate

**After a mainshock, the scarce resource is not a probability map. It is
crew-days before the next damaging aftershock — and the decision every
family faces tonight: sleep inside, or not?**

SakanGate is an offline, zero-dependency tool for low-resource
municipalities, civil defence and NGOs. Given a mainshock and the
aftershocks seen so far, it estimates the probability of a damaging
aftershock (**M≥5.5 within 150 km in the next 14 days**) at decision days
1/3/7/14/30, converts it into a per-district re-occupancy gate
(`DO_NOT_REOCCUPY / INSPECT_FIRST / RESTRICTED / REOCCUPY_MONITOR`), allocates
scarce building-inspection crew-days across districts with the original
**SAKAN** algorithm, and prints an Arabic re-occupancy sheet
(ورقة العودة للسكن) a coordinator can read aloud or post.

![Real CLI output on the Turkey 2023 day-7 example](docs/screenshots/01-cli-assess.png)

## Measured results (not promises)

Validated on **890 declustered M≥6.5 mainshock sequences** from the USGS
ComCat catalog (189,343 events M≥4.5, 2000–2026), grouped 5-fold
leave-sequence-out — every decision day of a sequence stays in one fold:

| Model | AUC | AP | Brier |
|---|---:|---:|---:|
| **SakanGate GB stumps (shipped)** | **0.798** | 0.535 | 0.110 |
| Logistic regression (from scratch) | 0.794 | **0.551** | **0.109** |
| Adapted Omori–Utsu (see below) | 0.789 | 0.538 | 0.122 |
| Plain Omori–Utsu | 0.783 | 0.510 | 0.126 |
| Båth heuristic (mainshock magnitude) | 0.694 | — | — |
| Climatology by decision day | 0.602 | 0.224 | 0.140 |

Temporal holdout (train ≤2018, test ≥2019): AUC 0.763. Day-1 decisions are
the most skilful (AUC 0.818, prevalence 25%); by day 30 skill falls to
0.713 — printed per day in `docs/benchmarks.md`, not averaged away.
Calibration is close (predicted 0.06 → realised 0.061 in the lowest bin).

**Adapted known algorithm:** Omori–Utsu decay `R(t)=K/(t+c)^p` with
empirical-Bayes shrinkage of `p` toward 1, an ETAS-lite secondary-triggering
boost from large aftershocks already seen, and a 0.8 expectation scale.
Measured before/after on the same held-out sequences: AUC 0.783 → 0.789,
AP 0.510 → 0.538, Brier 0.126 → 0.122; the win is early (day 1: 0.791 →
0.812) and it slightly loses at day 14 (0.775 → 0.769). A
short-time-incompleteness variant was tried first, measured worse, and
rejected — full variant table in `docs/algorithms.md`.

**Original algorithm — SAKAN** (Sequenced Aftershock-window Crew Allocation
under Nonstationary hazard), by Sharif Ahmed Mohammed Musaed AL-MAHMODI:
day-by-day greedy allocation of crew-days by marginal protected occupants
per building (occupants × fragility × spatial hazard kernel × remaining
Omori hazard share), minus travel, subject to a fairness floor that starts
every high-fragility district within two days. Backtested at day 7 on the
145 sequences that actually produced a damaging aftershock in the next
14 days (energy-weighted share of realised M≥5.5 events whose cell was
inspected before the event): **SAKAN 0.550** vs past-count-first 0.472,
nearest-first 0.396, random 0.143. The kernel term carries the measured
win; decay/travel ablations are printed honestly in `docs/benchmarks.md`.

![Measured skill by decision day](docs/screenshots/02-measured-skill.png)
![SAKAN policy backtest](docs/screenshots/03-policy-backtest.png)

## Quick start

```bash
pip install .
sakangate assess examples/turkey-2023-day7.json          # human sheet
sakangate assess examples/morocco-2023-day7.json --json  # machine output
```

Input is one JSON file: mainshock (magnitude, depth, days since),
aftershocks so far (`days_after`, `magnitude`, `distance_km`, `depth_km`),
districts (`name`, `distance_km`, `occupants`, `fragility` 0–1,
`buildings`), crews and inspections per crew-day. See
`docs/cli-reference.md` and `examples/` (real Turkey 2023, Morocco 2023 and
Kermanshah 2017 sequences; district inputs there are labelled illustrative).

**Catalog contract (0.2.0):** the model was trained on M≥4.5 events within
300 km of the mainshock, and `derive()` now enforces exactly that contract
at runtime — feed any wider or deeper catalog extract and far/small events
are excluded, counted (`dropped_far` / `dropped_small`) and reported, never
silently counted. This was measured, not assumed: on 4,450 real judgements
(890 sequences × decision days 1/3/7/14/30), feeding a ≤1000 km extract
straight into 0.1.0 flipped the reference district's gate in **20.7%** of
judgements — 0.72% of them dangerous downgrades — with mean |Δp_upper|
0.035; after the fix the wide extract is exactly invariant (max Δ = 0.0).
Protocol and numbers: `scripts/catalog_extract_benchmark.py` →
`docs/catalog-extract.json`. The M≥4.5 floor is contract parity (not
measurable from the M≥4.5 training catalog, declared as such).

![Catalog-extract invariance benchmark, real output](docs/screenshots/04-catalog-extract.png)

**Identity contract (0.3.0):** exact-duplicate aftershock records —
identical `(days_after, magnitude, distance_km, depth_km)` tuples, as
produced by merging catalog extracts from two agencies or re-appending
an updated extract — are counted once, not twice, and reported as
`dropped_duplicates`. Duplicates are in-contract, so the 0.2.0 filter
could not catch them. Measured on the same 4,450 real judgements
(extract concatenated with itself): 0.2.0 flipped the reference
district's gate in **19.8%** of judgements — 0.36% dangerous
downgrades, the rest upgrades keeping families out on double-counted
evidence — with mean |Δp_upper| 0.050; duplicating only the M≥5.5
records still flipped 5.9%. After the fix the doubled extract is
exactly invariant (max Δ = 0.0), and a guardrail check found **zero**
natural exact-tuple collisions among 102,334 distinct real events
(full precision and at example rounding), so dedupe deletes no real
event. Same identity gap on the district side: two districts sharing
a name used to collapse into one merged crew-schedule line; 0.3.0
refuses duplicate district names by name (CLI exit 2). Near-duplicates
(same event, slightly different magnitude/location from another
agency) are deliberately **not** merged — fuzzy matching could delete
real distinct events; that deduplication remains the operator's job,
declared here rather than hidden. Protocol and numbers:
`scripts/duplicate_identity_benchmark.py` → `docs/duplicate-identity.json`.

![Duplicate-identity invariance benchmark, real output](docs/screenshots/05-duplicate-identity.png)

**Artifact contract (0.4.0):** the shipped `model.json` is now validated
whole on load and refused by field name if malformed, with an embedded
sha256 for schema-valid-but-wrong values. Before, nothing was validated
and a missing `safety_kappa` silently defaulted to 1.0 — removing the
safety inflation without a word. Measured on the real Turkey 2023 day-7
example (clean safety upper bound 59.3%) with 26 one-field mutations of
the artifact: the old loader silently scored **23/26**, 9 of them harmful
(`init=-20` → upper bound 0.0% and a REOCCUPY gate; `safety_kappa=0.5` →
32.7%; NaN kappa → NaN probability and a REOCCUPY gate), and crashed
unnamed on 3. Now **26/26 are refused** (schema 23, sha256 3 — neither
claimed to do the other's job), the printed sheet carries the model
fingerprint and a valid-for date (or an explicit "date not supplied"
warning), and the CLI exits 3 on a refused artifact. Clean-example
probabilities are identical; headline validation unchanged, not re-run.
Protocol: `scripts/artifact_integrity_benchmark.py` →
`docs/artifact-integrity.json`.

![Artifact-integrity benchmark, real output](docs/screenshots/06-artifact-integrity.png)

**Input contract (0.5.0):** the assessment payload itself is now validated
whole before scoring and refused by field name — mainshock, aftershock and
district field types/ranges, whole-number crews, a real `YYYY-MM-DD` date,
non-empty districts, and unknown/misspelled keys (keys starting with `_`
remain operator metadata). Measured live on unmodified 0.4.0 with 42
one-field corruptions of the Turkey 2023 day-7 example (clean upper bound
59.3%, reference district `DO_NOT_REOCCUPY`): **37/42 scored silently, 13
harmful, 5 unnamed crashes** — fragility `-0.5` flipped the reference gate
to `REOCCUPY_MONITOR`, a misspelled `district` key printed an empty sheet
with exit 0, `crews=0` silently became one crew and cut the schedule
3360 → 560 buildings, `days_since=9999` dropped the upper bound to 12.0%.
Now **42/42 are refused by field name** and the clean example is identical;
CLI file/JSON errors exit 2 with a named message instead of a traceback.
Declared residuals: aftershocks after `days_since` are still excluded by
design (no future leakage), and an in-range-but-wrong value cannot be
detected by any contract. Headline validation unchanged, not re-run.
Protocol: `scripts/input_contract_benchmark.py` → `docs/input-contract.json`.

![Input-contract benchmark, real output](docs/screenshots/07-input-contract.png)



No internet, no account, no dependencies: Python ≥3.9 standard library only.
The model is an auditable JSON file (`src/sakangate/data/model.json`);
every number in a report can be traced to it.

## Why this exists

Turkey–Syria, February 2023: 59,488–62,013 deaths, more than 30,000
aftershocks, and 1.25 million buildings inspected within 17 days — triage
under a decaying hazard with far too few engineers. Morocco, September
2023: M6.8, ~2,900 deaths, fragile adobe villages. USGS publishes regional
aftershock probabilities; ShakeCast prioritises inspections but needs a
ShakeMap feed, a building inventory and a hosted server; OpenQuake models
hazard and loss. Within the sources searched for this project, none ships
an offline tool that turns the unfolding sequence into a district
re-occupancy gate plus a crew-day schedule plus an Arabic sheet, validated
leave-sequence-out. That combination is the claim — nothing larger.

## Algorithm provenance

| Component | Origin | What changed / evidence |
|---|---|---|
| Omori–Utsu decay, Gutenberg–Richter b-value, Båth's law | Literature (1894/1961/1944/1965) | Used as baselines and features |
| Adapted Omori–Utsu | Literature, adapted here | p-shrinkage + secondary-triggering boost + 0.8 scale; before/after table above; STAI variant rejected with numbers |
| Gradient-boosted stumps, logistic regression | Known methods, implemented from scratch | No ML library; auditable JSON stumps; Platt calibration on out-of-fold predictions |
| **SAKAN allocation** | **Original, by Sharif AL-MAHMODI** | Formulation, complexity, ablation and defence explanation in `docs/algorithms.md` |

## Limits — read before use

- Decision support only. It never overrides a structural engineer or
  civil-defence instructions; visibly cracked buildings stay empty whatever
  the model says. The sheet prints this in Arabic and English.
- ComCat under-reports small aftershocks far from networks; a national
  catalog adapter would sharpen early decisions. Yemen has no M≥6.5
  sequence in the training window — transfer there is a pilot claim.
- District fragility/occupants are the operator's inputs; garbage in,
  garbage gate out. The backtest exposure proxy is an aftershock kernel,
  not real occupancy (disclosed in `docs/benchmarks.md`).
- Probabilities are for M≥5.5 within 150 km in 14 days. A smaller, shallow
  aftershock under a fragile district can still kill; the gate thresholds
  and safety bound exist for exactly that reason.

## Reproduce

```bash
python3 scripts/fetch_data.py --workdir ../sakangate-work   # USGS ComCat, public domain
python3 scripts/train.py --workdir ../sakangate-work --export-model
python3 -m unittest discover -s tests -v
```

Every number above comes from `scripts/train.py` → `docs/evaluation.json`.

## Sustainability

The core is MIT and free forever for responders. Municipalities, insurers
and NGOs that need local-catalog calibration, fragility presets or
integration (alert feeds, GIS export) can open an issue — calibration packs
around the open core are how this sustains itself. No revenue, users or
deployments are claimed today.

*Built with AI assistance, disclosed plainly: the author designed the
problem, the SAKAN algorithm and the acceptance gates; AI helped implement
and measure. Every claim is tied to a file, test or measured table above.*
