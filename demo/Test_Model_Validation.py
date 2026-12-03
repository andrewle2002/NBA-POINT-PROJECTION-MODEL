"""Validate NBA points projections using cached game logs and current NBA positions.

Tests the top 150 players with most games started over the past 2 seasons.
Compares model's over/under predictions to:
  1. Season-average baseline at the time of the game
  2. Actual game results

Player game logs are loaded from cache; current positions are fetched from the NBA API.
For hybrid positions, all underlying matchup positions are averaged equally.
"""

from pathlib import Path
from datetime import datetime, timedelta
import time
import re
import shutil

import numpy as np
import pandas as pd
import requests
from nba_api.stats.endpoints import playergamelogs
from nba_api.stats.static import players

from Point_Projection import (
    get_player_data, project_player, _parse_date, _season_labels, _season_logs,
    FEATURE_COLUMNS, PLAYER_COLUMNS
)
from player_positions import find_player_id, fetch_player_position, matchup_position


DEMO_DIR = Path(__file__).resolve().parent
MATCHUP_DIR = DEMO_DIR / "matchups"
CACHE_DIR = DEMO_DIR / "cache" / "player_logs"
OUTPUT_DIR = DEMO_DIR / "validation_output"


def get_top_players_from_cache(n_games_started=150):
    """Get top N players by games started from cached CSV files."""
    print(f"Scanning cached CSV files for top {n_games_started} players...")
    
    if not CACHE_DIR.exists():
        print("  ERROR: No cache directory found!")
        return []
    
    player_stats = {}
    csv_files = list(CACHE_DIR.glob("*.csv"))
    print(f"  Found {len(csv_files)} cached CSV files")
    
    for csv_file in csv_files:
        try:
            df = pd.read_csv(csv_file)
            if not df.empty and "NAME" in df.columns:
                player_name = df["NAME"].iloc[0]
                games_count = len(df)
                if player_name not in player_stats:
                    player_stats[player_name] = {"games": games_count, "csv_path": csv_file}
                else:
                    # Keep the one with more games
                    if games_count > player_stats[player_name]["games"]:
                        player_stats[player_name] = {"games": games_count, "csv_path": csv_file}
        except Exception as e:
            continue
    
    # Sort by games and get top N
    sorted_players = sorted(player_stats.items(), key=lambda x: x[1]["games"], reverse=True)
    top_n = sorted_players[:n_games_started]
    
    print(f"  Found {len(player_stats)} unique players in cache")
    print(f"  Top {len(top_n)} players by games:")
    for idx, (name, info) in enumerate(top_n[:5], 1):
        print(f"    {idx}. {name}: {info['games']} games")
    print("    ...")
    
    return {name: info for name, info in top_n}


def load_player_data_from_cache(csv_path):
    """Load cached player data from CSV file."""
    try:
        df = pd.read_csv(csv_path)
        return df
    except Exception as e:
        print(f"    Error loading cache {csv_path}: {e}")
        return None


def calculate_season_average_at_date_from_data(player_data, game_date):
    """Calculate rolling season average PPG up to but not including the game date."""
    try:
        date_obj = _parse_date(game_date)
        
        if player_data.empty or "DATE" not in player_data.columns or "PTS" not in player_data.columns:
            return None
        
        # Parse dates and filter
        player_data = player_data.copy()
        player_data["GAME_DATE"] = pd.to_datetime(player_data["DATE"], errors='coerce')
        
        # Clean PTS column
        player_data["PTS"] = pd.to_numeric(
            player_data["PTS"].astype(str).str.replace('[^0-9.]', '', regex=True), 
            errors='coerce'
        )
        
        # Get all games before this date
        games_before = player_data[player_data["GAME_DATE"] < date_obj]
        if games_before.empty:
            return 0.0
        
        return float(games_before["PTS"].mean())
    except Exception as e:
        return None


def test_player_validation(player_name, cached_data, position, test_games=20):
    """Test a player's model predictions against actual results using cached data."""
    try:
        if cached_data is None or cached_data.empty:
            return None
        
        player_data = cached_data.copy()
        
        # Sort by date descending and take most recent games
        if "DATE" in player_data.columns:
            player_data["GAME_DATE_SORT"] = pd.to_datetime(player_data["DATE"], errors='coerce')
            player_data = player_data.sort_values("GAME_DATE_SORT", ascending=False).reset_index(drop=True)
        
        if len(player_data) < test_games:
            return None
        
        player_data = player_data.head(test_games)
        
        results = []
        correct_over_under = 0
        
        for idx, row in player_data.iterrows():
            try:
                game_date = str(row["DATE"])
                opponent = str(row["OPP"])
                actual_points = float(row["PTS"])
                
                # Get season average at this point in the season
                season_avg = calculate_season_average_at_date_from_data(cached_data, game_date)
                if season_avg is None or season_avg == 0:
                    continue
                
                # Get model projection
                try:
                    projection_result = project_player(
                        name=player_name,
                        position=position,
                        date=game_date,
                        opponent=opponent,
                        projection=season_avg
                    )
                except Exception as proj_error:
                    # Skip if projection fails
                    continue
                
                projected_mean = projection_result["mean"]
                over_chance = projection_result["over_chance"]
                under_chance = projection_result["under_chance"]
                
                # Determine if model was correct
                model_predicted_over = over_chance > 50
                actual_over = actual_points > season_avg
                was_correct = model_predicted_over == actual_over
                
                if was_correct:
                    correct_over_under += 1
                
                results.append({
                    "date": game_date,
                    "opponent": opponent,
                    "season_avg_prop": round(season_avg, 2),
                    "actual_points": round(actual_points, 2),
                    "model_projection": round(projected_mean, 2),
                    "over_chance": round(over_chance, 1),
                    "under_chance": round(under_chance, 1),
                    "model_predicted_over": model_predicted_over,
                    "actual_over": actual_over,
                    "correct": was_correct,
                    "distance_from_prop": round(abs(projected_mean - season_avg), 2),
                    "distance_from_actual": round(abs(projected_mean - actual_points), 2),
                })
                
                time.sleep(0.3)  # Rate limiting
            except Exception as e:
                continue
        
        if not results:
            return None
        
        accuracy = correct_over_under / len(results) if results else 0
        
        return {
            "player": player_name,
            "position": position,
            "games_tested": len(results),
            "over_under_accuracy": accuracy,
            "results": results
        }
    
    except Exception as e:
        return None


def main():
    """Run validation tests on top 150 players using cached data."""
    print("=" * 80)
    print("NBA POINTS PROJECTION MODEL VALIDATION (Using Cached CSV Data)")
    print("Testing over/under accuracy using season averages as props")
    print("=" * 80)
    
    # Create output directory
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    
    # Get top players from cache
    top_players_dict = get_top_players_from_cache(n_games_started=150)
    
    if not top_players_dict:
        print("No players found in cache!")
        return

    all_results = []
    success_count = 0
    top_players_list = list(top_players_dict.items())
    
    print(f"\nTesting {len(top_players_list)} players...")
    print("-" * 80)
    
    for idx, (player_name, info) in enumerate(top_players_list, 1):
        print(f"[{idx}/{len(top_players_list)}] {player_name}...", end=" ", flush=True)
        
        # Load from cache
        cached_data = load_player_data_from_cache(info["csv_path"])
        if cached_data is None:
            print("✗ Failed to load cache")
            continue
        
        try:
            player_id = find_player_id(player_name)
            nba_position = fetch_player_position(player_id)
            position = matchup_position(nba_position)
            time.sleep(0.6)
        except (ValueError, requests.RequestException) as exc:
            print(f"✗ Skipped (NBA position lookup failed: {exc})")
            continue

        player_result = test_player_validation(
            player_name, cached_data, position, test_games=20
        )
        
        if player_result:
            all_results.append(player_result)
            success_count += 1
            accuracy = player_result["over_under_accuracy"]
            print(f"✓ {player_result['games_tested']} games, {accuracy:.1%} accuracy")
            
            # Copy cached CSV to output directory
            try:
                output_cache_dir = OUTPUT_DIR / "cached_data"
                output_cache_dir.mkdir(parents=True, exist_ok=True)
                dest_file = output_cache_dir / info["csv_path"].name
                shutil.copy2(info["csv_path"], dest_file)
            except Exception:
                pass
        else:
            print("✗ Skipped (insufficient data)")
    
    print("-" * 80)
    print(f"\nSuccessfully tested {success_count}/{len(top_players_list)} players")
    
    if not all_results:
        print("No results to analyze.")
        return
    
    # Aggregate statistics
    total_games = sum(r["games_tested"] for r in all_results)
    total_correct = sum(r["over_under_accuracy"] * r["games_tested"] for r in all_results)
    overall_accuracy = total_correct / total_games if total_games > 0 else 0
    
    accuracies = [r["over_under_accuracy"] for r in all_results]
    
    print("\n" + "=" * 80)
    print("OVERALL MODEL PERFORMANCE")
    print("=" * 80)
    print(f"Total games tested:     {total_games}")
    print(f"Total predictions:      {len(all_results)} players")
    print(f"Overall accuracy:       {overall_accuracy:.1%} ({int(total_correct)}/{total_games})")
    print(f"Mean player accuracy:   {np.mean(accuracies):.1%}")
    print(f"Median player accuracy: {np.median(accuracies):.1%}")
    print(f"Std dev:                {np.std(accuracies):.1%}")
    print(f"Min accuracy:           {np.min(accuracies):.1%}")
    print(f"Max accuracy:           {np.max(accuracies):.1%}")
    
    # Top and bottom performers
    sorted_results = sorted(all_results, key=lambda x: x["over_under_accuracy"], reverse=True)
    
    print("\n" + "=" * 80)
    print("TOP 10 BEST PERFORMING PLAYERS")
    print("=" * 80)
    for i, r in enumerate(sorted_results[:10], 1):
        print(f"{i:2d}. {r['player']:<20} | {r['position']} | "
              f"{r['games_tested']:2d} games | {r['over_under_accuracy']:.1%}")
    
    print("\n" + "=" * 80)
    print("TOP 10 WORST PERFORMING PLAYERS")
    print("=" * 80)
    for i, r in enumerate(sorted_results[-10:], 1):
        print(f"{i:2d}. {r['player']:<20} | {r['position']} | "
              f"{r['games_tested']:2d} games | {r['over_under_accuracy']:.1%}")
    
    # Save detailed results to CSV
    detailed_rows = []
    for player_result in all_results:
        for game_result in player_result["results"]:
            detailed_rows.append({
                "player": player_result["player"],
                "position": player_result["position"],
                "date": game_result["date"],
                "opponent": game_result["opponent"],
                "season_avg_prop": game_result["season_avg_prop"],
                "actual_points": game_result["actual_points"],
                "model_projection": game_result["model_projection"],
                "over_chance": game_result["over_chance"],
                "under_chance": game_result["under_chance"],
                "model_predicted_over": game_result["model_predicted_over"],
                "actual_over": game_result["actual_over"],
                "correct": game_result["correct"],
                "distance_from_prop": game_result["distance_from_prop"],
                "distance_from_actual": game_result["distance_from_actual"],
            })
    
    if detailed_rows:
        detailed_df = pd.DataFrame(detailed_rows)
        output_path = OUTPUT_DIR / "model_validation_results.csv"
        detailed_df.to_csv(output_path, index=False)
        print(f"\n✓ Detailed results saved to: {output_path}")
    
    # Summary by player
    summary_rows = [
        {
            "player": r["player"],
            "position": r["position"],
            "games_tested": r["games_tested"],
            "over_under_accuracy": f"{r['over_under_accuracy']:.1%}"
        }
        for r in sorted_results
    ]
    
    summary_df = pd.DataFrame(summary_rows)
    summary_path = OUTPUT_DIR / "model_validation_summary.csv"
    summary_df.to_csv(summary_path, index=False)
    print(f"✓ Summary results saved to: {summary_path}")
    
    # Save output directory info
    print(f"\n✓ All cached data files saved to: {OUTPUT_DIR / 'cached_data'}")
    print(f"✓ Output directory: {OUTPUT_DIR}")
    
    print("\n" + "=" * 80)


if __name__ == "__main__":
    main()
