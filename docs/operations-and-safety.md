# Operations and safety

## Daily operating loop (coordinator)
1. Each morning, update the aftershock list from the national network /
   USGS / EMSC and re-run `sakangate assess`. Decision days 1–7 carry the
   most skill; re-gating daily is the intended use.
2. Announce gates per district; never announce a probability alone.
3. Log outcomes: gate issued, inspections completed, damaging aftershocks.
   The log is how κ and thresholds get recalibrated locally.
4. If a damaging aftershock occurs, reset: it becomes a new mainshock
   candidate for its own sequence assessment.

## Safety rules that override the model
- Visibly cracked, leaning or partially collapsed buildings: no entry,
  whatever the gate says.
- Hospitals, schools and dams get engineer inspection regardless of gate.
- A gate downgrade (toward re-occupancy) requires two consecutive daily
  assessments, not one quiet day.
- The tool never issues an all-clear; `REOCCUPY_MONITOR` means return with
  monitoring and aftershock drills, not safety guaranteed.

## Failure modes
- Catalog outage → aftershock list stale → probability biased low. Check
  the "aftershocks seen" count against felt reports before announcing.
- Wrong fragility inputs → wrong gates. Start conservative (higher
  fragility) for adobe/masonry districts.
- Crew capacity overestimated → schedule slips; completion days in the
  report assume the stated capacity every day.

## Data protection
District aggregates only. No names, no household data, nothing leaves the
machine. Do not paste private building lists into public issues.
