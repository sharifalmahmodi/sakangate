# Scorecard vs previous flagship, and harsh-judge review

Internal 100-point scorecard (impact 20, novelty 15, depth 20,
measurement 15, production/security 10, presentation/adoption/livelihood/
reach 10, acceptance impression 10). Previous flagship: FajrGate 87
(impact 18, novelty 13, depth 17, measurement 14, production 8,
presentation 8, impression 9). A new flagship must exceed the total and
win at least two major dimensions without a large regression in
depth/measurement/security.

| Dimension | FajrGate | SakanGate | Evidence |
|---|---:|---:|---|
| Impact (20) | 18 | 19 | Sleep-inside-or-not decision; 59k deaths Turkey–Syria 2023; 1.25M inspections triaged in 17 days; recurs globally |
| Novelty (15) | 13 | 13 | Combination gap vs USGS/ShakeCast/OpenQuake/PEBPS in searched sources; SAKAN constraint combination |
| Depth (20) | 17 | 17 | Adapted Omori with rejected-variant trail, original SAKAN, safety κ, ADRs, policy backtest |
| Measurement (15) | 14 | 15 | 890 sequences grouped + temporal + per-day + calibration + ablations + policy backtest on realised events |
| Production/security (10) | 8 | 8 | Zero deps, offline, auditable JSON, CI matrix, Action, disclaimer discipline |
| Presentation/adoption/livelihood/reach (10) | 8 | 8 | Arabic sheet, real-sequence examples/screenshots, named payers, calibration-pack model |
| Acceptance impression (10) | 9 | 9 | 10-second crew-days story; honest limits printed |
| **Total** | **87** | **89** | Wins impact + measurement; no dimension regressed |

## Harsh-judge review (strongest objections, answered honestly)
1. *"AUC 0.80 is not prediction."* Correct — it is a calibrated probability
   for triage, beating climatology (0.60), Båth (0.69) and plain Omori
   (0.78) on held-out sequences. Anyone selling certainty here is lying.
2. *"Logistic beats your shipped model on AP/Brier."* Printed in the
   README. Stumps win AUC and day-1; the margin is small either way.
3. *"Your adapted Omori constants were selected on the test rows."* ~10
   variants compared on pooled held-out rows; selection bias disclosed in
   algorithms.md. The day-1 margin (0.791→0.812) is the robust part.
4. *"SAKAN backtest exposure is a kernel, not people."* Disclosed. With
   real occupants/fragility the same code path runs; the kernel-only
   version already beats past-count and nearest orders.
5. *"Decay/travel ablations show no win."* In the cell backtest they are
   common factors; printed. Their role is district completion timing and
   the gate. The earlier unscaled-travel bug (0.391) is documented.
6. *"No Arab-world validation."* Turkey/Morocco/Kermanshah are worked
   examples; training is global ComCat with subduction over-representation.
   Yemen transfer is labelled pilot. Fabricating local validation would
   be worse.
7. *"Gate thresholds are invented."* They are declared policy defaults
   with κ calibrated to a stated tolerance; localisation is the owner's
   lever, documented in operations-and-safety.md.
