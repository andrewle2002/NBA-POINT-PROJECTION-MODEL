from pathlib import Path
from datetime import datetime, timedelta
import re
import time

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests
from nba_api.stats.endpoints import playergamelogs
from nba_api.stats.static import players
from sklearn.linear_model import LinearRegression
from sklearn.metrics import r2_score


DEMO_DIR = Path(__file__).resolve().parent
CACHE_DIR = DEMO_DIR / "cache" / "player_logs"
PLAYER_COLUMNS = ["NAME", "DATE", "TM", "OPP", "ORTG", "PTS", "USG%", "TS%",
                  "FGA", "FGM", "3PM", "3PA", "MIN"]


def _parse_date(date):
    for fmt in ("%m/%d/%Y", "%m/%d/%y", "%Y-%m-%d"):
        try:
            return datetime.strptime(date.strip(), fmt)
        except ValueError:
            continue
    raise ValueError(f"Unrecognized date format: {date!r}")


def _season_labels(date, n=3):
    start = date.year if date.month >= 10 else date.year - 1
    return [f"{start - i}-{str(start - i + 1)[-2:]}" for i in range(n)]


def _season_logs(player_id, season, date_to):
    options = dict(player_id_nullable=player_id, season_nullable=season,
                   date_to_nullable=date_to, timeout=30)
    base = playergamelogs.PlayerGameLogs(
        measure_type_player_game_logs_nullable="Base", **options
    ).get_data_frames()[0]
    time.sleep(1)
    advanced = playergamelogs.PlayerGameLogs(
        measure_type_player_game_logs_nullable="Advanced", **options
    ).get_data_frames()[0]
    time.sleep(1)
    if base.empty or advanced.empty:
        return base.iloc[0:0]
    return base.merge(advanced[["GAME_ID", "OFF_RATING", "USG_PCT", "TS_PCT"]], on="GAME_ID")


def get_player_data(name, date, n_games=35):
    """Get recent NBA API game logs strictly before date, caching results on disk."""
    if not isinstance(n_games, int) or isinstance(n_games, bool) or n_games < 1:
        raise ValueError("n_games must be a positive integer.")
    dt = _parse_date(date)
    cache_name = re.sub(r"[^\w-]+", "_", name.lower()).strip("_")
    suffix = "" if n_games == 50 else f"_{n_games}"
    cache = CACHE_DIR / f"{cache_name}_{dt:%Y-%m-%d}{suffix}.csv"
    if cache.exists():
        cached = pd.read_csv(cache)
        if set(PLAYER_COLUMNS).issubset(cached.columns):
            return cached.head(n_games)

    matches = players.find_players_by_full_name(name)
    if not matches:
        raise ValueError(f"Player not found: {name}")

    date_to = (dt - timedelta(days=1)).strftime("%m/%d/%Y")
    frames = []
    for season in _season_labels(dt):
        logs = _season_logs(matches[0]["id"], season, date_to)
        if not logs.empty:
            frames.append(logs)
        if sum(len(frame) for frame in frames) >= n_games:
            break
    if not frames:
        raise ValueError(f"No games found for {name} before {date}")

    df = pd.concat(frames, ignore_index=True)
    df["GAME_DATE"] = pd.to_datetime(df["GAME_DATE"])
    df = df.sort_values("GAME_DATE", ascending=False).head(n_games)
    
    result = pd.DataFrame({
        "NAME": df["PLAYER_NAME"],
        "DATE": df["GAME_DATE"].dt.strftime("%m/%d/%Y"),
        "TM": df["TEAM_ABBREVIATION"],
        "OPP": df["MATCHUP"].str.split().str[-1],
        "ORTG": df["OFF_RATING"],
        "PTS": df["PTS"],
        "USG%": df["USG_PCT"] * 100,
        "TS%": df["TS_PCT"] * 100,
        "FGA": df["FGA"],
        "FGM": df["FGM"],
        "3PM": df["FG3M"],
        "3PA": df["FG3A"],
        "MIN": df["MIN"],
    }).dropna().reset_index(drop=True)
    
    # Clean numeric columns: remove special characters and convert to numeric
    numeric_cols = ["ORTG", "PTS", "USG%", "TS%", "FGA", "FGM", "3PM", "3PA", "MIN"]
    for col in numeric_cols:
        if col in result.columns:
            # Remove ALL non-numeric characters except dots (decimals)
            # Handles: backticks, commas, quotes, etc.
            result[col] = pd.to_numeric(
                result[col].astype(str).str.replace(r'[^\d.]', '', regex=True),
                errors='coerce'
            )
            result[col] = result[col].fillna(0)
    
    if result.empty:
        raise ValueError(f"No complete game stats found for {name} before {date}")
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    result.to_csv(cache, index=False)

    return result


if __name__ == "__main__":
    # Example: Print LeBron James player data
    try:
        player_name = "LeBron James"
        game_date = "11/16/2026"
        num_games = 35
        
        print(f"\n{'='*80}")
        print(f"Fetching {num_games} games for {player_name} before {game_date}")
        print(f"{'='*80}\n")
        
        player_data = get_player_data(player_name, game_date, n_games=num_games)
        
        # Print summary
        print(f"\n📊 {player_name} - {len(player_data)} Games\n")
        print(player_data.to_string(index=False))
        
        # Print statistics
        print(f"\n{'='*80}")
        print("📈 STATISTICS")
        print(f"{'='*80}")
        numeric_cols = ["PTS", "USG%", "TS%", "FGA", "FGM", "3PM", "3PA", "MIN", "ORTG"]
        for col in numeric_cols:
            if col in player_data.columns:
                print(f"  {col:<6} - Mean: {player_data[col].mean():7.2f} | "
                      f"Median: {player_data[col].median():7.2f} | "
                      f"Std: {player_data[col].std():7.2f}")
        
    except Exception as e:
        print(f"❌ Error: {e}")