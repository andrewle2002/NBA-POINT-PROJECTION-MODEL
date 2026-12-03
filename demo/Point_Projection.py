"""Interactive command-line version of the NBA points projection demo."""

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
MATCHUP_DIR = DEMO_DIR / "matchups"
CACHE_DIR = DEMO_DIR / "cache" / "player_logs"
PLAYER_COLUMNS = ["NAME", "DATE", "TM", "OPP", "ORTG", "PTS", "USG%", "TS%",
                  "FGA", "FGM", "3PM", "3PA", "MIN"]
FEATURE_COLUMNS = ["PTS", "USG%", "TS%", "FGA", "FGM", "ORTG", "MIN", "3PM", "3PA"]
SIMULATION_COUNT = 10_000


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
    
    # Clean backticks from base data
    if not base.empty:
        for col in base.columns:
            if base[col].dtype == 'object':
                base[col] = base[col].astype(str).str.replace('`', '', regex=False)
    
    advanced = playergamelogs.PlayerGameLogs(
        measure_type_player_game_logs_nullable="Advanced", **options
    ).get_data_frames()[0]
    time.sleep(1)
    
    # Clean backticks from advanced data
    if not advanced.empty:
        for col in advanced.columns:
            if advanced[col].dtype == 'object':
                advanced[col] = advanced[col].astype(str).str.replace('`', '', regex=False)
    
    if base.empty or advanced.empty:
        return base.iloc[0:0]
    return base.merge(advanced[["GAME_ID", "OFF_RATING", "USG_PCT", "TS_PCT"]], on="GAME_ID")


def get_player_data(name, date, n_games=50):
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
            result[col] = pd.to_numeric(
                result[col].astype(str).str.replace('[^0-9.]', '', regex=True),
                errors='coerce'
            )
            result[col] = result[col].fillna(0)
    
    if result.empty:
        raise ValueError(f"No complete game stats found for {name} before {date}")
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    result.to_csv(cache, index=False)
    return result


def get_defensive_matchup(position):
    """Average each underlying positional matchup for broad or hybrid positions."""
    position = str(position).strip().upper()
    broad_positions = {"G": ("PG", "SG"), "F": ("SF", "PF"), "C": ("C",)}
    parts = position.split("-")
    if position in ("G", "F") or len(parts) > 1:
        if any(part not in broad_positions for part in parts) or len(set(parts)) != len(parts):
            raise ValueError(f"Unsupported matchup position: {position!r}.")
        positions = [pos for part in parts for pos in broad_positions[part]]
        matchups = [get_defensive_matchup(pos) for pos in positions]
        if any(data.keys() != matchups[0].keys() for data in matchups[1:]):
            raise ValueError(f"Matchup team lists differ for position {position}.")
        return {
            team: {stat: sum(data[team][stat] for data in matchups) / len(matchups)
                   for stat in ("pts", "3pm")}
            for team in matchups[0]
        }

    path = MATCHUP_DIR / f"{str(position).strip().lower()}.csv"
    if not path.is_file():
        raise ValueError(f"No matchup data found for position {position!r}.")

    team_data = pd.read_csv(path, skipinitialspace=True)
    team_data.columns = team_data.columns.str.strip().str.lower()
    if not {"team", "pts", "3pm"}.issubset(team_data.columns):
        raise ValueError(f"Matchup file {path.name} must contain team, pts and 3pm columns.")
    team_data = team_data.dropna(subset=["team"])
    team_data["team"] = team_data["team"].astype(str).str.strip().str.upper()
    for column in ("pts", "3pm"):
        team_data[column] = pd.to_numeric(team_data[column], errors="raise")
    if team_data.empty or team_data[["pts", "3pm"]].isna().any().any():
        raise ValueError(f"Matchup file {path.name} contains missing matchup values.")
    return team_data.set_index("team")[["pts", "3pm"]].to_dict("index")


def project_player(name, position, date, opponent, projection):
    """Run the notebook's regression/simulation model and return its summary."""
    team_allowed = get_defensive_matchup(position)
    opponent = str(opponent).strip().upper()
    if opponent not in team_allowed:
        raise ValueError(f"No matchup data for opponent {opponent!r} at position {position}.")

    player_data = get_player_data(name, date)
    missing = set(FEATURE_COLUMNS).difference(player_data.columns)
    if missing:
        raise RuntimeError(f"Stats for {name} are missing required columns: {', '.join(sorted(missing))}")

    point = player_data["PTS"].to_numpy(dtype=float)
    if len(point) < 2:
        raise RuntimeError(f"Not enough game history to project {name}.")

    values = {column: player_data[column].to_numpy(dtype=float) for column in FEATURE_COLUMNS}
    means = {column: np.mean(data) for column, data in values.items()}
    stds = {column: np.std(data) for column, data in values.items()}

    r2_values = []
    for column in FEATURE_COLUMNS:
        feature_model = LinearRegression()
        feature_model.fit(values[column].reshape(-1, 1), point)
        r2_values.append(r2_score(point, feature_model.predict(values[column].reshape(-1, 1))))

    weights = np.asarray(r2_values, dtype=float)
    weight_total = weights.sum()
    if not np.isfinite(weight_total) or weight_total <= 0:
        raise ValueError(f"Cannot calculate feature weights for {name}.")
    weights /= weight_total

    iterations = max(1, SIMULATION_COUNT // len(point))
    simulated_points = np.empty((iterations, len(point)), dtype=float)
    for iteration in range(iterations):
        simulated_features = []
        for column in FEATURE_COLUMNS:
            noise = np.random.normal(means[column], stds[column], len(point))
            simulated_features.append(values[column] + noise)
        weighted_features = np.column_stack(simulated_features) * weights
        prediction_model = LinearRegression()
        prediction_model.fit(weighted_features, point)
        simulated_points[iteration] = prediction_model.predict(weighted_features)

    league_pts = np.mean([stats["pts"] for stats in team_allowed.values()])
    league_3pm = np.mean([stats["3pm"] for stats in team_allowed.values()])
    league_non3 = league_pts - 3 * league_3pm
    mean_points = means["PTS"]
    if league_3pm <= 0 or league_non3 <= 0 or mean_points <= 0:
        raise ValueError("Cannot calculate matchup adjustment with zero or invalid scoring averages.")
    opp = team_allowed[opponent]
    factor_3 = opp["3pm"] / league_3pm
    factor_non3 = (opp["pts"] - 3 * opp["3pm"]) / league_non3
    share_3 = float(np.clip(3 * means["3PM"] / mean_points, 0, 1))
    matchup_factor = share_3 * factor_3 + (1 - share_3) * factor_non3
    simulated_points = np.clip(simulated_points * matchup_factor, 0, None)

    projected_mean = float(np.mean(simulated_points))
    over_chance = float(np.mean(simulated_points > float(projection)) * 100)
    under_chance = float(np.mean(simulated_points < float(projection)) * 100)
    return {
        "median": float(np.median(simulated_points)),
        "mean": projected_mean,
        "ceiling": float(np.max(simulated_points)),
        "floor": float(np.min(simulated_points)),
        "over_chance": over_chance,
        "under_chance": under_chance,
        "weights": dict(zip(FEATURE_COLUMNS, weights)),
        "r2_values": dict(zip(FEATURE_COLUMNS, r2_values)),
        "factor_3": factor_3,
        "factor_non3": factor_non3,
        "share_3": share_3,
        "matchup_factor": matchup_factor,
        "simulated_points": simulated_points.flatten(),
    }


def main():
    name = input("Enter player name (or q to quit): ").strip()
    if name.lower() in {"q", "quit", "exit"}:
        print("Goodbye.")
        return
    if not name:
        print("Player name required.")
        return

    date = input("Enter game date (mm/dd/yyyy or mm/dd/yy): ").strip()
    if not date:
        print("Date required.")
        return

    position = input("Enter position (G, F, C, G-F, F-C, PG, SG, SF, PF, or ALL): ").strip().upper()
    if not position:
        print("Position required.")
        return

    opponent = input("Enter opponent team (e.g., NYK, LAL): ").strip().upper()
    if not opponent:
        print("Opponent required.")
        return

    try:
        prop = float(input("Enter point projection (prop): ").strip())
    except ValueError:
        print("Invalid projection value.")
        return

    try:
        print(f"\nProjecting {name} (date: {date}, opponent: {opponent}, position: {position}, prop: {prop} points)...")
        result = project_player(
            name=name,
            position=position,
            date=date,
            opponent=opponent,
            projection=prop,
        )
    except (OSError, ValueError, RuntimeError, requests.RequestException) as exc:
        print(f"Error: {exc}")
        return

    print(f"\n{name} points projection")
    print(f"  Median:  {result['median']:.2f}")
    print(f"  Mean:    {result['mean']:.2f}")
    print(f"  Ceiling: {result['ceiling']:.2f}")
    print(f"  Floor:   {result['floor']:.2f}")
    print(f"  Over {prop}:  {result['over_chance']:.2f}%")
    print(f"  Under {prop}: {result['under_chance']:.2f}%")
    print("\nCustom weights (normalized R-squared):")
    for feature, weight in result["weights"].items():
        print(f"  {feature:<5} weight = {weight:.4f}   (R-squared = {result['r2_values'][feature]:.3f})")
    print(f"  (sum = {sum(result['weights'].values()):.4f})")
    print(f"\nMatchup vs {opponent}: 3PM factor {result['factor_3']:.3f}, "
          f"non-3 factor {result['factor_non3']:.3f}")
    print(f"Player 3-point share: {result['share_3']:.1%} -> "
          f"blended matchup factor {result['matchup_factor']:.3f}")
    plt.hist(result["simulated_points"], bins=30, color="blue", alpha=0.7)
    plt.title(name + " Distribution of Predicted Points")
    plt.xlabel("Predicted Points")
    plt.ylabel("Frequency")
    plt.show()


if __name__ == "__main__":
    main()