"""Export current-season regular/playoff players with their current NBA API positions."""

import sys
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests
from nba_api.stats.endpoints import playergamelogs

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from player_positions import PositionUnavailableError, fetch_player_position


OUTPUT = Path(__file__).resolve().parent / "players.csv"


def current_season():
    now = datetime.now()
    start = now.year if now.month >= 10 else now.year - 1
    return f"{start}-{str(start + 1)[-2:]}"


def fetch_players(season):
    """Fetch regular-season/playoff participants and their current positions."""
    frames = []
    for season_type in ("Regular Season", "Playoffs"):
        logs = playergamelogs.PlayerGameLogs(
            season_nullable=season,
            season_type_nullable=season_type,
            measure_type_player_game_logs_nullable="Base",
            timeout=30,
        ).get_data_frames()
        if not logs:
            raise ValueError(f"NBA API returned no {season_type} game-log table.")
        if not logs[0].empty:
            frames.append(logs[0])
    if not frames:
        raise ValueError(f"No NBA game logs found for season {season}.")
    games = pd.concat(frames, ignore_index=True)
    if not {"PLAYER_ID", "PLAYER_NAME"}.issubset(games.columns):
        raise ValueError("NBA game logs are missing player IDs or names.")
    if games[["PLAYER_ID", "PLAYER_NAME"]].isna().any().any():
        raise ValueError("NBA game logs contain missing player IDs or names.")

    players = games[["PLAYER_ID", "PLAYER_NAME"]].drop_duplicates("PLAYER_ID")
    results = []
    for index, (_, player) in enumerate(players.iterrows(), 1):
        player_id = int(player["PLAYER_ID"])
        name = str(player["PLAYER_NAME"]).strip()
        if not name:
            raise ValueError(f"NBA game logs contain a blank name for player {player_id}.")
        try:
            position = fetch_player_position(player_id)
        except PositionUnavailableError as exc:
            print(f"Position unavailable for {name} ({player_id}): {exc}", file=sys.stderr)
            position = None
        except (requests.RequestException, ValueError) as exc:
            raise RuntimeError(f"Position lookup failed for {name} ({player_id}): {exc}") from exc
        results.append({"name": name, "position": position})
        if index % 25 == 0 or index == len(players):
            print(f"Fetched positions for {index}/{len(players)} players.")
        time.sleep(0.6)
    return pd.DataFrame(results, columns=["name", "position"])


def main():
    try:
        season = current_season()
        players = fetch_players(season)
        players.to_csv(OUTPUT, index=False, encoding="utf-8")
    except (requests.RequestException, ValueError, RuntimeError, OSError) as exc:
        print(f"Could not export NBA players: {exc}", file=sys.stderr)
        return 1

    missing = players["position"].isna().sum()
    print(f"Saved {len(players)} players from {season} to {OUTPUT} ({missing} missing positions).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
