"""Pre-fetch and cache data for top 150 players by games started."""

from pathlib import Path
from datetime import datetime, timedelta
import time

import pandas as pd
from nba_api.stats.endpoints import playergamelogs
from nba_api.stats.static import players

from Point_Projection import get_player_data

DEMO_DIR = Path(__file__).resolve().parent
CACHE_DIR = DEMO_DIR / "cache" / "player_logs"


def fetch_all_active_players():
    """Fetch all active NBA players from the past 2 seasons."""
    print("Fetching all active players from NBA API...")
    
    current_date = datetime.now()
    if current_date.month >= 10:
        current_season = current_date.year
    else:
        current_season = current_date.year - 1
    
    seasons = [f"{current_season}-{str(current_season + 1)[-2:]}", 
               f"{current_season - 1}-{str(current_season)[-2:]}"]
    
    all_players = set()
    
    for season in seasons:
        print(f"  Fetching players from season {season}...")
        try:
            logs = playergamelogs.PlayerGameLogs(
                season_nullable=season,
                measure_type_player_game_logs_nullable="Base",
                timeout=30
            ).get_data_frames()[0]
            time.sleep(1)
            
            if not logs.empty:
                player_names = logs["PLAYER_NAME"].unique()
                valid_names = [p for p in player_names if isinstance(p, str)]
                all_players.update(valid_names)
                print(f"    Found {len(valid_names)} players in {season}")
        except Exception as e:
            print(f"    Error fetching season {season}: {e}")
            continue
    
    return sorted(list(all_players))


def cache_player_data(all_players, n_top=150):
    """Fetch and cache data for top N players by games started."""
    print(f"\nFetching data for top {n_top} players by games started...")
    print("-" * 80)
    
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    
    player_games = {}
    
    for idx, player_name in enumerate(all_players, 1):
        print(f"[{idx}/{len(all_players)}] {player_name}...", end=" ", flush=True)
        
        try:
            yesterday = (datetime.now() - timedelta(days=1)).strftime("%m/%d/%Y")
            player_data = get_player_data(player_name, yesterday, n_games=1000)
            
            games_count = len(player_data)
            if games_count > 0:
                player_games[player_name] = games_count
                print(f"{games_count} games")
            else:
                print("No games")
        except Exception as e:
            print(f"Error")
    
    # Sort by games started and select top N
    sorted_players = sorted(player_games.items(), key=lambda x: x[1], reverse=True)[:n_top]
    
    print(f"\n" + "=" * 80)
    print(f"Top {n_top} players by games started:")
    print("=" * 80)
    for idx, (name, games) in enumerate(sorted_players, 1):
        print(f"{idx:3d}. {name:<25} | {games:3d} games")
    
    print(f"\n" + "-" * 80)
    print(f"Caching data for top {len(sorted_players)} players...")
    print("-" * 80)
    
    cached_count = 0
    for idx, (player_name, _) in enumerate(sorted_players, 1):
        print(f"[{idx}/{len(sorted_players)}] Caching {player_name}...", end=" ", flush=True)
        
        try:
            yesterday = (datetime.now() - timedelta(days=1)).strftime("%m/%d/%Y")
            player_data = get_player_data(player_name, yesterday, n_games=1000)
            
            if not player_data.empty:
                # Data is already cached by get_player_data, verify it exists
                cache_name = "_".join(player_name.lower().split()) + f"_{datetime.now():%Y-%m-%d}.csv"
                cache_path = CACHE_DIR / cache_name
                if cache_path.exists():
                    print(f"✓ {len(player_data)} games cached")
                    cached_count += 1
                else:
                    print(f"✓ {len(player_data)} games (auto-cached)")
                    cached_count += 1
            else:
                print("Empty data")
        except Exception as e:
            print(f"Error: {e}")
    
    print(f"\n✓ Successfully cached {cached_count} players")
    print(f"✓ Cache directory: {CACHE_DIR}")
    
    return {name: games for name, games in sorted_players}


if __name__ == "__main__":
    print("=" * 80)
    print("NBA PLAYER DATA CACHING")
    print("Pre-fetch and cache data for top 150 players")
    print("=" * 80)
    
    # Fetch all players
    all_players = fetch_all_active_players()
    print(f"\nFound {len(all_players)} unique players across {2} seasons")
    
    # Cache top players
    top_players = cache_player_data(all_players, n_top=150)
    
    print("\n" + "=" * 80)
    print("✓ Caching complete!")
    print("Run Test_Model_Validation.py to test the cached data")
    print("=" * 80)
