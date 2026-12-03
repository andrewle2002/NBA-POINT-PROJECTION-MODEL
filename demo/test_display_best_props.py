import unittest

import pandas as pd

from Display_Best_Props import build_best_props


class BestPropsTests(unittest.TestCase):
    def test_includes_both_sides_only_when_edge_strictly_exceeds_five(self):
        projections = pd.DataFrame([
            {
                "game_date": "2026-12-02",
                "game_time_et": "7:00 PM ET",
                "team": "BOS",
                "opponent": "NYK",
                "player": "Over Player",
                "position": "PG",
                "lineup_status": "Confirmed Lineup",
                "fanduel_points_line": 20.5,
                "fanduel_over_odds": -110,
                "fanduel_under_odds": -110,
                "fanduel_over_implied_pct": 50.0,
                "fanduel_under_implied_pct": 50.0,
                "model_over_edge_pct": 99.0,
                "model_under_edge_pct": 99.0,
                "over_chance": 55.1,
                "under_chance": 44.9,
                "projected_mean": 22.0,
                "projected_median": 21.5,
                "projected_floor": 10.0,
                "projected_ceiling": 35.0,
                "projection_error": "",
            },
            {
                "game_date": "2026-12-02",
                "game_time_et": "7:00 PM ET",
                "team": "NYK",
                "opponent": "BOS",
                "player": "Borderline Player",
                "position": "C",
                "lineup_status": "Confirmed Lineup",
                "fanduel_points_line": 15.5,
                "fanduel_over_odds": -110,
                "fanduel_under_odds": -110,
                "fanduel_over_implied_pct": 50.0,
                "fanduel_under_implied_pct": 50.0,
                "model_over_edge_pct": 99.0,
                "model_under_edge_pct": 99.0,
                "over_chance": 45.0,
                "under_chance": 55.0,
                "projected_mean": 14.0,
                "projected_median": 14.0,
                "projected_floor": 5.0,
                "projected_ceiling": 26.0,
                "projection_error": "",
            },
            {
                "game_date": "2026-12-02",
                "game_time_et": "7:00 PM ET",
                "team": "NYK",
                "opponent": "BOS",
                "player": "Under Player",
                "position": "C",
                "lineup_status": "Confirmed Lineup",
                "fanduel_points_line": 15.5,
                "fanduel_over_odds": -110,
                "fanduel_under_odds": -110,
                "fanduel_over_implied_pct": 50.0,
                "fanduel_under_implied_pct": 50.0,
                "model_over_edge_pct": 99.0,
                "model_under_edge_pct": 99.0,
                "over_chance": 44.8,
                "under_chance": 55.2,
                "projected_mean": 14.0,
                "projected_median": 14.0,
                "projected_floor": 5.0,
                "projected_ceiling": 26.0,
                "projection_error": "",
            },
            {
                "game_date": "2026-12-02",
                "game_time_et": "7:00 PM ET",
                "team": "LAL",
                "opponent": "DEN",
                "player": "Failed Player",
                "position": "SG",
                "lineup_status": "Expected Lineup",
                "fanduel_points_line": 10.5,
                "fanduel_over_odds": -110,
                "fanduel_under_odds": -110,
                "fanduel_over_implied_pct": 50.0,
                "fanduel_under_implied_pct": 50.0,
                "model_over_edge_pct": 99.0,
                "model_under_edge_pct": 99.0,
                "over_chance": 70.0,
                "under_chance": 30.0,
                "projected_mean": None,
                "projected_median": None,
                "projected_floor": None,
                "projected_ceiling": None,
                "projection_error": "Model failed",
            },
        ])

        best = build_best_props(projections)

        self.assertEqual(len(best), 2)
        self.assertEqual(best.iloc[0]["player"], "Under Player")
        self.assertEqual(best.iloc[0]["side"], "UNDER")
        self.assertAlmostEqual(best.iloc[0]["edge_percentage_points"], 5.2)
        self.assertEqual(best.iloc[1]["player"], "Over Player")
        self.assertEqual(best.iloc[1]["side"], "OVER")


if __name__ == "__main__":
    unittest.main()
