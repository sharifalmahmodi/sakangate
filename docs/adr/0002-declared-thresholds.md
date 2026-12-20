# ADR 0002: Declared gate thresholds + calibrated safety bound

Gate thresholds are policy, not physics: they encode how much risk a
community accepts to sleep indoors. Learning them would hide a values
decision inside a model. Instead thresholds are declared constants and
only the safety odds-inflation κ is calibrated, against a stated
tolerance on held-out sequences, with the full κ curve published.
