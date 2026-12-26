import json
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from sakangate.allocate import (gate_for, remaining_hazard_share,
                                sakan_allocate, spatial_weight)
from sakangate.cli import assess, main as cli_main
from sakangate.features import FEATURES, derive
from sakangate.model import load_model, predict_proba, safety_upper

DISTRICTS = [
    {"name": "Near fragile", "distance_km": 10, "occupants": 5000, "fragility": 0.9, "buildings": 200},
    {"name": "Far sturdy", "distance_km": 120, "occupants": 5000, "fragility": 0.3, "buildings": 200},
    {"name": "Mid", "distance_km": 50, "occupants": 2000, "fragility": 0.6, "buildings": 100},
]
AFTER = [{"days_after": 0.5 + i * 0.3, "magnitude": 5.6 - i * 0.1,
          "distance_km": 20 + i * 5, "depth_km": 10} for i in range(12)]


class TestFeatures(unittest.TestCase):
    def test_feature_set_complete(self):
        feats, extras = derive(7.8, 10, 7, AFTER)
        self.assertEqual(set(feats), set(FEATURES))
        self.assertTrue(all(math.isfinite(v) for v in feats.values()))
        self.assertEqual(extras["n55"], 2)

    def test_future_events_ignored(self):
        future = AFTER + [{"days_after": 20, "magnitude": 6.5, "distance_km": 5, "depth_km": 10}]
        f1, _ = derive(7.8, 10, 7, AFTER)
        f2, _ = derive(7.8, 10, 7, future)
        self.assertEqual(f1, f2)

    def test_no_aftershocks(self):
        feats, extras = derive(6.8, 18, 3, [])
        self.assertEqual(extras["n_aftershocks"], 0)
        self.assertTrue(all(math.isfinite(v) for v in feats.values()))

    def test_wide_extract_invariant(self):
        # 0.2.0: events beyond the 300 km training contract must not move
        # any feature, and must be counted as dropped, not silently used.
        wide = AFTER + [
            {"days_after": 1.0, "magnitude": 6.9, "distance_km": 850, "depth_km": 10},
            {"days_after": 2.0, "magnitude": 5.8, "distance_km": 301, "depth_km": 10},
        ]
        f1, _ = derive(7.8, 10, 7, AFTER)
        f2, extras = derive(7.8, 10, 7, wide)
        self.assertEqual(f1, f2)
        self.assertEqual(extras["dropped_far"], 2)
        self.assertEqual(extras["dropped_small"], 0)

    def test_small_events_invariant(self):
        # A local M>=2.5 catalog must not inflate rates vs the M>=4.5
        # training contract.
        deep = AFTER + [{"days_after": 0.5 + i * 0.1, "magnitude": 3.1,
                         "distance_km": 15, "depth_km": 8} for i in range(30)]
        f1, _ = derive(7.8, 10, 7, AFTER)
        f2, extras = derive(7.8, 10, 7, deep)
        self.assertEqual(f1, f2)
        self.assertEqual(extras["dropped_small"], 30)

    def test_unenforced_reproduces_0_1_0(self):
        wide = AFTER + [{"days_after": 1.0, "magnitude": 6.9,
                         "distance_km": 850, "depth_km": 10}]
        f_old, extras = derive(7.8, 10, 7, wide, enforce_contract=False)
        f_new, _ = derive(7.8, 10, 7, wide)
        self.assertNotEqual(f_old, f_new)
        self.assertEqual(extras["dropped_far"], 0)

    def test_exact_duplicates_counted_once(self):
        # 0.3.0: merging two identical agency extracts must not
        # double-count every event (measured gate flips in 19.8% of
        # 4,450 real judgements before the fix).
        f1, _ = derive(7.8, 10, 7, AFTER)
        f2, extras = derive(7.8, 10, 7, AFTER + [dict(a) for a in AFTER])
        self.assertEqual(f1, f2)
        self.assertEqual(extras["dropped_duplicates"], len(AFTER))
        self.assertEqual(extras["n_aftershocks"], len(AFTER))

    def test_large_event_duplicates_counted_once(self):
        large = [dict(a) for a in AFTER if a["magnitude"] >= 5.5]
        f1, _ = derive(7.8, 10, 7, AFTER)
        f2, extras = derive(7.8, 10, 7, AFTER + large)
        self.assertEqual(f1, f2)
        self.assertEqual(extras["dropped_duplicates"], len(large))

    def test_near_duplicates_not_merged(self):
        # Same event with a slightly different magnitude is NOT merged:
        # fuzzy matching could delete real distinct events (declared
        # limit). Both records count, and nothing is dropped.
        near = [dict(AFTER[0], magnitude=AFTER[0]["magnitude"] + 0.1)]
        _, extras = derive(7.8, 10, 7, AFTER + near)
        self.assertEqual(extras["dropped_duplicates"], 0)
        self.assertEqual(extras["n_aftershocks"], len(AFTER) + 1)

    def test_no_dedupe_reproduces_0_2_0(self):
        f_old, extras = derive(7.8, 10, 7, AFTER + [dict(a) for a in AFTER],
                               dedupe=False)
        f_new, _ = derive(7.8, 10, 7, AFTER)
        self.assertNotEqual(f_old, f_new)
        self.assertEqual(extras["dropped_duplicates"], 0)
        self.assertEqual(extras["n_aftershocks"], 2 * len(AFTER))

    def test_more_aftershocks_raise_expectation(self):
        _, quiet = derive(7.0, 10, 7, AFTER[:2])
        _, busy = derive(7.0, 10, 7, AFTER)
        self.assertGreater(busy["expected_damaging_adapted"],
                           quiet["expected_damaging_adapted"])


class TestModel(unittest.TestCase):
    def test_model_ships_and_predicts_in_range(self):
        model = load_model()
        self.assertGreater(len(model["stumps"]), 50)
        feats, _ = derive(7.8, 10, 7, AFTER)
        p = predict_proba(feats, model)
        self.assertTrue(0.0 < p < 1.0)

    def test_busier_sequence_scores_higher(self):
        model = load_model()
        quiet, _ = derive(6.6, 30, 30, AFTER[:1])
        busy, _ = derive(7.8, 10, 1, AFTER)
        self.assertGreater(predict_proba(busy, model), predict_proba(quiet, model))

    def test_safety_upper_inflates_odds_not_past_one(self):
        for p in (0.01, 0.1, 0.5, 0.9):
            upper = safety_upper(p)
            self.assertGreaterEqual(upper, p)
            self.assertLess(upper, 1.0)


class TestAllocate(unittest.TestCase):
    def test_spatial_weight_decays_with_floor(self):
        self.assertGreater(spatial_weight(0), spatial_weight(100))
        self.assertGreaterEqual(spatial_weight(10000), 0.05)

    def test_remaining_share_decays(self):
        shares = [remaining_hazard_share(7, d) for d in range(0, 15, 3)]
        self.assertEqual(shares, sorted(shares, reverse=True))
        self.assertAlmostEqual(shares[0], 1.0, places=6)

    def test_gate_thresholds(self):
        self.assertEqual(gate_for(0.25), "DO_NOT_REOCCUPY")
        self.assertEqual(gate_for(0.10), "INSPECT_FIRST")
        self.assertEqual(gate_for(0.05), "RESTRICTED")
        self.assertEqual(gate_for(0.01), "REOCCUPY_MONITOR")

    def test_schedule_respects_capacity_and_finishes(self):
        schedule, results = sakan_allocate(DISTRICTS, 0.3, 7, crews=2,
                                           buildings_per_crew_day=50)
        per_day = {}
        for s in schedule:
            per_day[s["day"]] = per_day.get(s["day"], 0) + s["buildings_done"]
        self.assertTrue(all(v <= 100 for v in per_day.values()))
        self.assertTrue(all(r["done_day"] for r in results))

    def test_near_fragile_first(self):
        _, results = sakan_allocate(DISTRICTS, 0.3, 7, crews=1,
                                    buildings_per_crew_day=50)
        by_name = {r["name"]: r for r in results}
        self.assertLess(by_name["Near fragile"]["done_day"],
                        by_name["Far sturdy"]["done_day"])
        self.assertEqual(by_name["Near fragile"]["gate"], "DO_NOT_REOCCUPY")

    def test_fairness_floor_hard_guarantee(self):
        districts = [
            {"name": "Huge near", "distance_km": 5, "occupants": 500000,
             "fragility": 0.85, "buildings": 5000},
            {"name": "Remote fragile", "distance_km": 140, "occupants": 300,
             "fragility": 0.95, "buildings": 50},
        ]
        _, results = sakan_allocate(districts, 0.3, 7, crews=2,
                                    buildings_per_crew_day=50)
        by_name = {r["name"]: r for r in results}
        self.assertLessEqual(by_name["Remote fragile"]["start_day"], 2)

    def test_fairness_floor_starts_fragile_early(self):
        districts = [
            {"name": "Huge sturdy", "distance_km": 5, "occupants": 100000,
             "fragility": 0.2, "buildings": 500},
            {"name": "Remote fragile", "distance_km": 140, "occupants": 300,
             "fragility": 0.95, "buildings": 50},
        ]
        _, results = sakan_allocate(districts, 0.3, 7, crews=1,
                                    buildings_per_crew_day=50)
        by_name = {r["name"]: r for r in results}
        self.assertLessEqual(by_name["Remote fragile"]["start_day"], 2)


    def test_duplicate_district_names_refused(self):
        # 0.3.0: two districts sharing a name used to collapse into one
        # merged schedule line; now refused by name.
        districts = [
            {"name": "Centre", "distance_km": 10, "occupants": 5000,
             "fragility": 0.9, "buildings": 100},
            {"name": "Centre", "distance_km": 60, "occupants": 3000,
             "fragility": 0.85, "buildings": 100},
        ]
        with self.assertRaises(ValueError) as ctx:
            sakan_allocate(districts, 0.3, 7)
        self.assertIn("'Centre'", str(ctx.exception))


class TestAssess(unittest.TestCase):
    def test_end_to_end(self):
        payload = {"mainshock": {"magnitude": 7.8, "depth_km": 10, "days_since": 7},
                   "aftershocks": AFTER, "districts": DISTRICTS, "crews": 2}
        result = assess(payload)
        self.assertTrue(0 < result["p_damaging"] < 1)
        self.assertGreaterEqual(result["p_upper"], result["p_damaging"])
        self.assertEqual(len(result["districts"]), 3)
        self.assertEqual(result["dropped_duplicates"], 0)
        json.dumps(result)  # serialisable

    def test_assess_reports_dropped_duplicates(self):
        payload = {"mainshock": {"magnitude": 7.8, "depth_km": 10, "days_since": 7},
                   "aftershocks": AFTER + [dict(a) for a in AFTER],
                   "districts": DISTRICTS, "crews": 2}
        result = assess(payload)
        self.assertEqual(result["dropped_duplicates"], len(AFTER))
        self.assertEqual(result["n_aftershocks"], len(AFTER))

    def test_cli_refuses_duplicate_district_names(self):
        import tempfile
        payload = {"mainshock": {"magnitude": 7.8, "depth_km": 10, "days_since": 7},
                   "aftershocks": AFTER,
                   "districts": [DISTRICTS[0], dict(DISTRICTS[1], name=DISTRICTS[0]["name"])],
                   "crews": 2}
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump(payload, fh)
            path = fh.name
        try:
            self.assertEqual(cli_main(["assess", path]), 2)
        finally:
            os.unlink(path)


class TestArtifactContract(unittest.TestCase):
    """0.4.0: malformed model artifacts refused by field name."""

    def _mutated(self, fn):
        import copy
        from sakangate.model import load_model
        model = copy.deepcopy(load_model())
        fn(model)
        return model

    def test_shipped_artifact_validates(self):
        from sakangate.model import load_model, validate_model
        validate_model(load_model())

    def test_missing_kappa_refused_by_name(self):
        from sakangate.model import ModelContractError, validate_model
        with self.assertRaises(ModelContractError) as ctx:
            validate_model(self._mutated(lambda d: d.pop("safety_kappa")))
        self.assertIn("safety_kappa", str(ctx.exception))

    def test_kappa_below_one_refused(self):
        from sakangate.model import ModelContractError, validate_model
        with self.assertRaises(ModelContractError):
            validate_model(self._mutated(lambda d: d.update(safety_kappa=0.5)))

    def test_schema_valid_wrong_value_caught_by_checksum(self):
        from sakangate.model import ModelContractError, validate_model
        model = self._mutated(lambda d: d.update(init=-20.0))
        validate_model(model, check_checksum=False)  # schema alone passes
        with self.assertRaises(ModelContractError) as ctx:
            validate_model(model)
        self.assertIn("sha256", str(ctx.exception))

    def test_predict_refuses_mutated_model(self):
        from sakangate.model import ModelContractError, predict_proba
        payload = {"mainshock": {"magnitude": 7.8, "depth_km": 10, "days_since": 7},
                   "aftershocks": AFTER, "districts": DISTRICTS, "crews": 2}
        feats = assess(payload)["features"]
        with self.assertRaises(ModelContractError):
            predict_proba(feats, self._mutated(lambda d: d.update(lr=-d["lr"])))

    def test_sheet_carries_fingerprint_and_validity(self):
        from sakangate.report import render
        payload = {"mainshock": {"magnitude": 7.8, "depth_km": 10, "days_since": 7},
                   "aftershocks": AFTER, "districts": DISTRICTS, "crews": 2}
        sheet = render(assess(payload))
        self.assertIn("Model fingerprint:", sheet)
        self.assertIn("date not supplied", sheet)
        dated = render(assess(dict(payload, date="2023-02-13")))
        self.assertIn("Sheet valid for: 2023-02-13", dated)


class TestInputContract(unittest.TestCase):
    """0.5.0: malformed assessment payloads refused by field name."""

    def _payload(self):
        return {"mainshock": {"magnitude": 7.8, "depth_km": 10, "days_since": 7},
                "aftershocks": [dict(a) for a in AFTER],
                "districts": [dict(d) for d in DISTRICTS], "crews": 2}

    def test_negative_fragility_refused_not_reoccupy(self):
        from sakangate.contracts import InputContractError
        payload = self._payload()
        payload["districts"][0]["fragility"] = -0.5
        with self.assertRaises(InputContractError) as ctx:
            assess(payload)
        self.assertIn("fragility", str(ctx.exception))

    def test_typo_key_and_empty_districts_refused(self):
        from sakangate.contracts import InputContractError
        payload = self._payload()
        payload["district"] = payload.pop("districts")
        with self.assertRaises(InputContractError):
            assess(payload)
        payload = self._payload(); payload["districts"] = []
        with self.assertRaises(InputContractError):
            assess(payload)

    def test_bool_and_fractional_crews_refused(self):
        from sakangate.contracts import InputContractError
        for bad in (True, 0, -2, 2.9, "2"):
            payload = self._payload(); payload["crews"] = bad
            with self.assertRaises(InputContractError):
                assess(payload)

    def test_clean_payload_and_metadata_keys_pass(self):
        payload = self._payload(); payload["_comment"] = "operator note"
        result = assess(payload)
        self.assertIn("p_upper", result)
        payload["date"] = "next-tuesday"
        from sakangate.contracts import InputContractError
        with self.assertRaises(InputContractError):
            assess(payload)


if __name__ == "__main__":
    unittest.main()
