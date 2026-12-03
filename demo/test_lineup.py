import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pandas as pd

import Daily_Lineup_Projections as daily_projections
from lineup import parse_lineups, save_daily_lineups


class LineupTests(unittest.TestCase):
    def test_matchup_refresh_runs_once_per_day_and_survives_failures(self):
        with tempfile.TemporaryDirectory() as folder:
            marker = Path(folder) / "PG.csv"
            with patch.object(daily_projections.matchup_scraper, "main") as scrape:
                self.assertTrue(daily_projections.refresh_matchup_data(folder))
                scrape.assert_called_once_with(Path(folder))

                marker.write_text("team, pts, fg%, 3pm\n")
                self.assertFalse(daily_projections.refresh_matchup_data(folder))
                self.assertEqual(scrape.call_count, 1)

                tomorrow = datetime.now().date() + timedelta(days=1)
                scrape.side_effect = RuntimeError("layout changed")
                self.assertFalse(daily_projections.refresh_matchup_data(folder, tomorrow))
                self.assertEqual(scrape.call_count, 2)

    def test_parser_keeps_starters_and_omits_injured_players(self):
        html = """
        <div class="lineup is-nba">
          <div class="lineup__time">7:00 PM ET</div>
          <div class="lineup__box">
            <a class="lineup__team is-visit"><div class="lineup__abbr">BOS</div></a>
            <a class="lineup__team is-home"><div class="lineup__abbr">NYK</div></a>
            <ul class="lineup__list is-visit">
              <li class="lineup__status is-confirmed">Confirmed Lineup</li>
              <li class="lineup__player"><div class="lineup__pos">PG</div><a title="Player One">P. One</a></li>
              <li class="lineup__player"><div class="lineup__pos">SG</div><a title="Player Two">P. Two</a></li>
              <li class="lineup__player"><div class="lineup__pos">SF</div><a title="Player Three">P. Three</a></li>
              <li class="lineup__player"><div class="lineup__pos">PF</div><a title="Player Four">P. Four</a></li>
              <li class="lineup__player"><div class="lineup__pos">C</div><a title="Player Five">P. Five</a></li>
              <li class="lineup__title">MAY NOT PLAY</li>
              <li class="lineup__player"><div class="lineup__pos">G</div><a title="Injured Player">I. Player</a></li>
            </ul>
            <ul class="lineup__list is-home">
              <li class="lineup__status is-projected">Projected Lineup</li>
              <li class="lineup__player"><div class="lineup__pos">PG</div><a title="Home Player">H. Player</a></li>
            </ul>
          </div>
        </div>
        """

        lineups = parse_lineups(
            html,
            game_date="2026-12-02",
            captured_at="2026-12-02T18:00:00-05:00",
        )

        away = lineups[lineups["home_away"] == "away"]
        home = lineups[lineups["home_away"] == "home"]
        self.assertEqual(len(away), 5)
        self.assertNotIn("Injured Player", lineups["player"].tolist())
        self.assertEqual(away.iloc[0]["opponent"], "NYK")
        self.assertEqual(away.iloc[0]["lineup_status"], "Confirmed Lineup")
        self.assertEqual(home.iloc[0]["lineup_status"], "Projected Lineup")
        self.assertEqual(away.iloc[0]["game_time_et"], "7:00 PM ET")

    def test_daily_archive_appends_subsequent_snapshots(self):
        lineup = pd.DataFrame([{
            "game_date": "2026-12-02",
            "captured_at": "2026-12-02T18:00:00-05:00",
            "player": "Player One",
        }])
        with tempfile.TemporaryDirectory() as directory:
            path = save_daily_lineups(lineup, directory)
            save_daily_lineups(lineup.assign(captured_at="2026-12-02T18:05:00-05:00"), directory)
            saved = pd.read_csv(path)

        self.assertEqual(len(saved), 2)
        self.assertEqual(saved["captured_at"].nunique(), 2)

    def test_projection_runner_uses_fanduel_line_and_compares_implied_odds(self):
        lineups = pd.DataFrame([{
            "game_date": "2026-12-02",
            "player": "Player One",
            "position": "PG",
            "opponent": "BOS",
            "team": "NYK",
        }])
        fanduel_props = pd.DataFrame([{
            "game_date": "2026-12-02",
            "captured_at": "2026-12-02T18:00:00-05:00",
            "player": "Player One",
            "team": "NYK",
            "points_line": 14.5,
            "over_odds": -110,
            "under_odds": -110,
        }])
        projection = {
            "mean": 18.0,
            "median": 17.5,
            "floor": 8.0,
            "ceiling": 29.0,
            "over_chance": 60.0,
            "under_chance": 40.0,
        }
        with patch.object(daily_projections, "find_player_id", return_value=1):
            with patch.object(
                daily_projections.players,
                "get_players",
                return_value=[{"id": 1, "full_name": "Player One"}],
            ):
                with patch.object(
                    daily_projections,
                    "project_player",
                    return_value=projection,
                ) as project_player:
                    results = daily_projections.run_lineup_projections(
                        lineups, fanduel_props
                    )

        project_player.assert_called_once_with(
            name="Player One",
            position="PG",
            date="12/02/2026",
            opponent="BOS",
            projection=14.5,
        )
        self.assertEqual(results.iloc[0]["fanduel_points_line"], 14.5)
        self.assertAlmostEqual(results.iloc[0]["fanduel_over_implied_pct"], 110 / 210 * 100)
        self.assertAlmostEqual(
            results.iloc[0]["model_over_edge_pct"], 60.0 - 110 / 210 * 100
        )
        self.assertEqual(results.iloc[0]["projected_mean"], 18.0)
        self.assertEqual(results.iloc[0]["projection_error"], "")

    def test_projection_runner_does_not_fall_back_without_fanduel_line(self):
        lineups = pd.DataFrame([{
            "game_date": "2026-12-02",
            "player": "Player One",
            "position": "PG",
            "opponent": "BOS",
            "team": "NYK",
        }])
        with patch.object(daily_projections, "project_player") as project_player:
            results = daily_projections.run_lineup_projections(
                lineups, pd.DataFrame(columns=["player", "team", "points_line"])
            )

        project_player.assert_not_called()
        self.assertIn("No matching FanDuel points prop", results.iloc[0]["projection_error"])
        self.assertTrue(pd.isna(results.iloc[0]["projected_mean"]))


if __name__ == "__main__":
    unittest.main()
