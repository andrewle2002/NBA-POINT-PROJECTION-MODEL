# NBA Player Prop Projection

Projects NBA player points for today's starters, compares the model to FanDuel's points props, and lists the props where the model's chance beats the sportsbook's implied odds.

## Daily workflow

Run everything from the `demo` folder.

```powershell
cd demo
python Daily_Lineup_Projections.py   
python Display_Best_Props.py         
```

`Daily_Lineup_Projections.py:
1. Refreshes defense-vs-position matchup CSVs (once per day; keeps old files if the download fails).
2. Scrapes today's starting lineups from RotoWire.
3. Scrapes FanDuel points lines and odds from RotoWire.
4. Runs the model for each starter, using the FanDuel line as the prop line.
5. Appends the results to `demo/lineup_projections/YYYY-MM-DD.csv`.

`Display_Best_Props.py` reads the latest projections CSV and:
- prints props with an edge above 5%,
- writes `demo/reports/best_props_<date>.html` (qualifying props) and `demo/reports/all_projections_<date>.html` (every projected player).

**Edge** = model chance for the side − FanDuel implied probability (vig included), in percentage points.

## Saved data

| Folder | Contents |
| --- | --- |
| `demo/lineup_history/` | Starters, one CSV per day (append-only) |
| `demo/fanduel_prop_history/` | FanDuel points lines/odds, one CSV per day |
| `demo/lineup_projections/` | Model output per player, one CSV per day |
| `demo/matchups/` | Points / 3PM allowed by team and position |
| `demo/cache/player_logs/` | NBA API game logs, cached per player per day |
| `demo/reports/` | Generated HTML reports |

Runs on the same day append new snapshots, so a CSV can contain duplicates from repeat runs.

## Main scripts

| Script | Purpose |
| --- | --- |
| `Daily_Lineup_Projections.py` | End-to-end daily runner |
| `Display_Best_Props.py` | Console and HTML reports |
| `Point_Projection.py` | The projection model (`project_player`); also an interactive CLI |
| `lineup.py` | RotoWire lineup scraper and archive |
| `fanduel_props.py` | FanDuel points props scraper and archive |
| `player_positions.py` | Player-name and position lookups |
| `matchups/matchup.py` | Downloads defense-vs-position data |

Not part of the daily flow: `Test_Model_Validation.py` and `Confidence_Analysis.py` (model backtests), `Cache_Player_Data.py` (optional cache pre-warm), `Player List/`, `demo.ipynb`, and the root `test.py`.

## Setup

Python 3 with: `pandas`, `numpy`, `requests`, `lxml`, `scikit-learn`, `matplotlib`, `nba_api`.

```powershell
pip install pandas numpy requests lxml scikit-learn matplotlib nba_api
```

## Tests

From the `demo` folder:

```powershell
python -m unittest test_lineup test_fanduel_props test_display_best_props test_player_positions
```
