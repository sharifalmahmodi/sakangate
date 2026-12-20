# CLI reference

```
sakangate assess INPUT.json [--json] [--no-safety]
```

- `INPUT.json`: `mainshock {magnitude, depth_km, days_since}`,
  `aftershocks [{days_after, magnitude, distance_km, depth_km}]`,
  `districts [{name, distance_km, occupants, fragility, buildings}]`,
  optional `crews` (default 3), `buildings_per_crew_day` (default 25).
- Default output: human sheet — probability, safety upper bound, Omori
  expectations, per-district gate and completion day, day-by-day crew
  schedule, Arabic re-occupancy sheet, safety disclaimer.
- `--json`: full machine-readable result including the 21 features.
- `--no-safety`: gate on the raw probability instead of the κ-inflated
  upper bound. For analysis; not recommended for public announcements.

Exit code 0 on success. The tool reads only the input file and the bundled
model JSON; it never touches the network.

GitHub Action: `uses: sharifalmahmodi/sakangate@v0.1.0` with
`input: path/to/assessment.json` runs the same assessment in CI.
