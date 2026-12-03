import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

import player_positions
import Point_Projection
from Point_Projection import get_defensive_matchup
import Test_Model_Validation as validation


class PlayerPositionTests(unittest.TestCase):
    def test_api_position_and_hybrid_matchup_positions(self):
        frame = pd.DataFrame([{"POSITION": "Forward-Guard"}])
        with patch.object(player_positions.commonplayerinfo, "CommonPlayerInfo") as endpoint:
            endpoint.return_value.get_data_frames.return_value = [frame]
            position = player_positions.fetch_player_position(42)
        endpoint.assert_called_once_with(player_id=42, timeout=30)
        self.assertEqual(position, "Forward-Guard")
        for label, expected in [
            ("Guard", "G"), ("Forward", "F"), ("Center", "C"),
            ("Forward-Guard", "F-G"), ("Guard-Forward", "G-F"),
            ("Forward-Center", "F-C"), ("Center-Forward", "C-F"),
        ]:
            with self.subTest(label=label):
                self.assertEqual(player_positions.matchup_position(label), expected)

    def test_missing_and_unknown_positions_are_errors(self):
        for frames in ([], [pd.DataFrame([{"POSITION": None}])]):
            with patch.object(player_positions.commonplayerinfo, "CommonPlayerInfo") as endpoint:
                endpoint.return_value.get_data_frames.return_value = frames
                with self.assertRaises(ValueError):
                    player_positions.fetch_player_position(42)
        with self.assertRaises(ValueError):
            player_positions.matchup_position("Unknown")
        with self.assertRaises(ValueError):
            player_positions.matchup_position("Guard-Unknown")

    def test_resolves_exact_normalized_name_and_rejects_ambiguity(self):
        players = [
            {"id": 1, "full_name": "Nikola Jokić"},
            {"id": 2, "full_name": "Nikola Jovic"},
        ]
        with patch.object(player_positions.players, "get_players", return_value=players):
            self.assertEqual(player_positions.find_player_id("Nikola Jokic"), 1)
            with self.assertRaises(ValueError):
                player_positions.find_player_id("Nikola")
        players.append({"id": 3, "full_name": "Nikola Jokic"})
        with patch.object(player_positions.players, "get_players", return_value=players):
            with self.assertRaises(ValueError):
                player_positions.find_player_id("Nikola Jokic")

    def test_broad_matchups_average_existing_position_files(self):
        for category, first, second in [("G", "PG", "SG"), ("F", "SF", "PF")]:
            with self.subTest(category=category):
                actual = get_defensive_matchup(category)
                first_data = get_defensive_matchup(first)
                second_data = get_defensive_matchup(second)
                self.assertEqual(actual.keys(), first_data.keys())
                self.assertEqual(actual.keys(), second_data.keys())
                for team in actual:
                    for stat in ("pts", "3pm"):
                        self.assertEqual(
                            actual[team][stat],
                            (first_data[team][stat] + second_data[team][stat]) / 2,
                        )

    def test_broad_matchup_rejects_mismatched_team_lists(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "pg.csv").write_text("team,pts,3pm\nATL,10,2\n", encoding="utf-8")
            (path / "sg.csv").write_text("team,pts,3pm\nBOS,20,3\n", encoding="utf-8")
            with patch.object(Point_Projection, "MATCHUP_DIR", path):
                with self.assertRaisesRegex(ValueError, "team lists differ"):
                    get_defensive_matchup("G")

    def test_hybrid_matchups_average_each_underlying_position(self):
        cases = [
            ("Guard-Forward", ("PG", "SG", "SF", "PF")),
            ("Forward-Guard", ("SF", "PF", "PG", "SG")),
            ("Forward-Center", ("SF", "PF", "C")),
            ("Center-Forward", ("C", "SF", "PF")),
        ]
        for label, positions in cases:
            with self.subTest(label=label):
                actual = get_defensive_matchup(player_positions.matchup_position(label))
                components = [get_defensive_matchup(position) for position in positions]
                self.assertEqual(len(actual), 30)
                for team in actual:
                    for stat in ("pts", "3pm"):
                        expected = sum(data[team][stat] for data in components) / len(components)
                        self.assertAlmostEqual(actual[team][stat], expected)

    def test_validation_passes_nba_position_to_projection(self):
        games = pd.DataFrame([
            {"DATE": "02/02/2026", "OPP": "ATL", "PTS": 15},
            {"DATE": "02/01/2026", "OPP": "BOS", "PTS": 10},
        ])
        projection = {"mean": 12, "over_chance": 60, "under_chance": 40}
        with patch.object(validation, "project_player", return_value=projection) as project:
            with patch.object(validation.time, "sleep"):
                result = validation.test_player_validation("Test Player", games, "G-F", test_games=1)
        project.assert_called_once_with(
            name="Test Player", position="G-F", date="02/02/2026",
            opponent="ATL", projection=10,
        )
        self.assertEqual(result["position"], "G-F")
        self.assertEqual(result["games_tested"], 1)


if __name__ == "__main__":
    unittest.main()
