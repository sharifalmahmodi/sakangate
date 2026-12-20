# FAQ

**Does SakanGate predict earthquakes?** No. It estimates, after a
mainshock has happened, the probability of a damaging aftershock in the
next 14 days, and sequences inspection crews. Mainshock prediction is not
claimed or attempted.

**Why M≥5.5 within 150 km?** A damaging-aftershock definition that is
measurable in ComCat across 890 sequences and relevant to already-weakened
buildings. Smaller shallow events can still damage fragile housing — that
is why fragility enters the gate and why cracked buildings stay empty
regardless of the number.

**Why not just use the USGS aftershock forecast?** Use it too. USGS gives
regional probabilities; SakanGate adds the district gate, the crew-day
schedule and the Arabic sheet for places without ShakeMap/inventory/server
infrastructure, and prints its own leave-sequence-out skill.

**My catalog reports M≥3 aftershocks. Can I feed those?** Counts would
inflate versus training (M≥4.5). Filter to M≥4.5, or recalibrate with
`scripts/train.py` on your catalog — the pipeline is the product as much
as the shipped model.

**What does fragility mean?** Operator judgement 0–1: share/weakness of
the district's building stock (adobe/unreinforced masonry near 0.9,
engineered concrete near 0.3). It is an input, not a measurement.

**Is the Arabic sheet a fatwa/official order?** No. It is a coordinator's
announcement aid; official instructions always win, and the sheet says so.
