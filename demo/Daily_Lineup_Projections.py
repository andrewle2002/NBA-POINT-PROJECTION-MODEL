"""Fetch today's starters and FanDuel points props, run projections, and save results."""

from datetime import datetime
from pathlib import Path

import pandas as pd
import requests
from nba_api.stats.static import players

from Point_Projection import MATCHUP_DIR, project_player
from fanduel_props import (
    fetch_fanduel_points_props,
    normalize_player_name,
    save_daily_fanduel_props,
)
from lineup import fetch_daily_lineups, save_daily_lineups
from matchups import matchup as matchup_scraper
from player_positions import find_player_id


DEMO_DIR = Path(__file__).resolve().parent
PROJECTION_OUTPUT_DIR = DEMO_DIR / "lineup_projections"


def refresh_matchup_data(matchup_dir=MATCHUP_DIR, today=None):
    """Re-download defense-vs-position CSVs once per day; keep old files on failure."""
    matchup_dir = Path(matchup_dir)
    today = today or datetime.now().date()
    marker = matchup_dir / "PG.csv"
    if marker.exists() and datetime.fromtimestamp(marker.stat().st_mtime).date() == today:
        return False
    try:
        matchup_scraper.main(matchup_dir)
    except (ImportError, OSError, ValueError, RuntimeError, requests.RequestException) as exc:
        print(f"Could not refresh matchup data ({exc}); using the existing CSVs.")
        return False
    return True


def _canonical_player_name(name):
    """Map the lineup site's spelling to the NBA API's full player name."""
    player_id = find_player_id(name)
    matches = [
        player["full_name"]
        for player in players.get_players()
        if player["id"] == player_id
    ]
    if len(matches) != 1:
        raise ValueError(f"Could not resolve one canonical NBA name for {name!r}.")
    return matches[0]


def _american_implied_probability(odds):
    if odds is None or pd.isna(odds):
        return None
    odds = float(odds)
    if odds == 0:
        raise ValueError("American odds cannot be zero.")
    if odds > 0:
        return 100 / (odds + 100)
    return -odds / (-odds + 100)


def _optional_number(value):
    if value is None or pd.isna(value):
        return None
    return float(value)


def run_lineup_projections(lineups, fanduel_props):
    """Project listed starters against their FanDuel points lines."""
    props_by_player = {}
    for prop in fanduel_props.to_dict("records"):
        key = (normalize_player_name(prop["player"]), str(prop["team"]).upper())
        if key in props_by_player:
            raise ValueError(
                f"Multiple FanDuel points rows found for {prop['player']} ({prop['team']})."
            )
        props_by_player[key] = prop

    results = []
    for lineup in lineups.to_dict("records"):
        row = dict(lineup)
        row.update({
            "prop_captured_at": "",
            "fanduel_points_line": None,
            "fanduel_over_odds": None,
            "fanduel_under_odds": None,
            "fanduel_over_implied_pct": None,
            "fanduel_under_implied_pct": None,
            "market_over_no_vig_pct": None,
            "market_under_no_vig_pct": None,
            "model_over_edge_pct": None,
            "model_under_edge_pct": None,
            "over_chance": None,
            "under_chance": None,
            "projected_mean": None,
            "projected_median": None,
            "projected_floor": None,
            "projected_ceiling": None,
            "projection_error": "",
        })
        try:
            prop_key = (normalize_player_name(row["player"]), str(row["team"]).upper())
            prop = props_by_player.get(prop_key)
            if prop is None:
                raise ValueError("No matching FanDuel points prop was found.")

            row["prop_captured_at"] = prop["captured_at"]
            row["fanduel_points_line"] = _optional_number(prop["points_line"])
            row["fanduel_over_odds"] = _optional_number(prop["over_odds"])
            row["fanduel_under_odds"] = _optional_number(prop["under_odds"])
            if row["fanduel_points_line"] is None:
                raise ValueError("FanDuel has no points line available for this player.")

            over_implied = _american_implied_probability(row["fanduel_over_odds"])
            under_implied = _american_implied_probability(row["fanduel_under_odds"])
            row["fanduel_over_implied_pct"] = (
                over_implied * 100 if over_implied is not None else None
            )
            row["fanduel_under_implied_pct"] = (
                under_implied * 100 if under_implied is not None else None
            )
            if over_implied is not None and under_implied is not None:
                total_implied = over_implied + under_implied
                row["market_over_no_vig_pct"] = over_implied / total_implied * 100
                row["market_under_no_vig_pct"] = under_implied / total_implied * 100
                row["model_over_edge_pct"] = None
                row["model_under_edge_pct"] = None
            game_date = datetime.strptime(row["game_date"], "%Y-%m-%d")
            model_date = game_date.strftime("%m/%d/%Y")
            canonical_name = _canonical_player_name(row["player"])
            projection = project_player(
                name=canonical_name,
                position=row["position"],
                date=model_date,
                opponent=row["opponent"],
                projection=row["fanduel_points_line"],
            )
            row.update({
                "projected_mean": projection["mean"],
                "projected_median": projection["median"],
                "projected_floor": projection["floor"],
                "projected_ceiling": projection["ceiling"],
                "over_chance": projection["over_chance"],
                "under_chance": projection["under_chance"],
            })
            if row["fanduel_over_implied_pct"] is not None:
                row["model_over_edge_pct"] = (
                    row["over_chance"] - row["fanduel_over_implied_pct"]
                )
            if row["fanduel_under_implied_pct"] is not None:
                row["model_under_edge_pct"] = (
                    row["under_chance"] - row["fanduel_under_implied_pct"]
                )
        except (OSError, ValueError, RuntimeError, requests.RequestException) as exc:
            row["projection_error"] = str(exc)
            print(f"Skipped {row['player']}: {exc}")
        results.append(row)

    return pd.DataFrame(results)


def save_daily_projections(results, output_dir=PROJECTION_OUTPUT_DIR):
    """Append this run's projections to the date-specific CSV history."""
    if results.empty or "game_date" not in results.columns:
        raise ValueError("Cannot save an empty projection dataset.")

    dates = results["game_date"].dropna().unique()
    if len(dates) != 1:
        raise ValueError("A projection output must contain exactly one game date.")

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{dates[0]}.csv"
    results.to_csv(
        output_path,
        mode="a",
        header=not output_path.exists(),
        index=False,
        encoding="utf-8",
    )
    return output_path


def main():
    refresh_matchup_data()
    lineups = fetch_daily_lineups()
    lineup_path = save_daily_lineups(lineups)
    print(f"Archived {len(lineups)} starters to {lineup_path}")

    game_dates = lineups["game_date"].dropna().unique()
    if len(game_dates) != 1:
        raise ValueError("Fetched lineups must contain exactly one game date.")
    fanduel_props = fetch_fanduel_points_props(expected_date=game_dates[0])
    props_path = save_daily_fanduel_props(fanduel_props)
    print(f"Archived {len(fanduel_props)} FanDuel points props to {props_path}")

    results = run_lineup_projections(lineups, fanduel_props)
    projection_path = save_daily_projections(results)
    successful = results["projection_error"].eq("").sum()
    print(f"Projected {successful}/{len(results)} starters.")
    print(f"Saved projection results to {projection_path}")


if __name__ == "__main__":
    main()
