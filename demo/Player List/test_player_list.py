import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import requests

import Player_List


class PlayerListTests(unittest.TestCase):
    def test_exports_each_player_once_with_nba_position(self):
        games = pd.DataFrame([
            {"PLAYER_ID": 1, "PLAYER_NAME": "José Alvarado"},
            {"PLAYER_ID": 2, "PLAYER_NAME": "Jayson Tatum"},
            {"PLAYER_ID": 1, "PLAYER_NAME": "José Alvarado"},
        ])
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "players.csv"
            with patch.object(Player_List.playergamelogs, "PlayerGameLogs") as endpoint:
                endpoint.return_value.get_data_frames.return_value = [games]
                with patch.object(Player_List, "fetch_player_position",
                                  side_effect=["Guard", "Forward-Guard"]) as position:
                    with patch.object(Player_List, "OUTPUT", output):
                        with patch.object(Player_List, "current_season", return_value="2026-27"):
                            with patch.object(Player_List.time, "sleep"):
                                with contextlib.redirect_stdout(io.StringIO()):
                                    self.assertEqual(Player_List.main(), 0)
            self.assertEqual(endpoint.call_count, 2)
            self.assertEqual(
                [call.kwargs["season_type_nullable"] for call in endpoint.call_args_list],
                ["Regular Season", "Playoffs"],
            )
            self.assertEqual([call.args[0] for call in position.call_args_list], [1, 2])
            players = pd.read_csv(output)

        self.assertEqual(
            players.to_dict("records"),
            [
                {"name": "José Alvarado", "position": "Guard"},
                {"name": "Jayson Tatum", "position": "Forward-Guard"},
            ],
        )

    def test_position_failure_does_not_export_partial_list(self):
        games = pd.DataFrame([{"PLAYER_ID": 1, "PLAYER_NAME": "Test Player"}])
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "players.csv"
            with patch.object(Player_List.playergamelogs, "PlayerGameLogs") as endpoint:
                endpoint.return_value.get_data_frames.return_value = [games]
                with patch.object(Player_List, "fetch_player_position",
                                  side_effect=requests.HTTPError("403")):
                    with patch.object(Player_List, "OUTPUT", output):
                        with contextlib.redirect_stderr(io.StringIO()) as errors:
                            self.assertEqual(Player_List.main(), 1)
            self.assertIn("Test Player", errors.getvalue())
            self.assertIn("403", errors.getvalue())
            self.assertFalse(output.exists())

    def test_empty_game_logs_are_reported(self):
        with patch.object(Player_List.playergamelogs, "PlayerGameLogs") as endpoint:
            endpoint.return_value.get_data_frames.return_value = [pd.DataFrame()]
            with self.assertRaisesRegex(ValueError, "No NBA game logs"):
                Player_List.fetch_players("2026-27")

    def test_missing_nba_position_is_reported_without_dropping_player(self):
        games = pd.DataFrame([{"PLAYER_ID": 1, "PLAYER_NAME": "Test Player"}])
        with patch.object(Player_List.playergamelogs, "PlayerGameLogs") as endpoint:
            endpoint.return_value.get_data_frames.return_value = [games]
            with patch.object(Player_List, "fetch_player_position",
                              side_effect=Player_List.PositionUnavailableError("no position")):
                with patch.object(Player_List.time, "sleep"):
                    with contextlib.redirect_stderr(io.StringIO()) as errors:
                        with contextlib.redirect_stdout(io.StringIO()):
                            players = Player_List.fetch_players("2026-27")
        self.assertEqual(players["name"].tolist(), ["Test Player"])
        self.assertTrue(pd.isna(players["position"].iloc[0]))
        self.assertIn("Test Player", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
