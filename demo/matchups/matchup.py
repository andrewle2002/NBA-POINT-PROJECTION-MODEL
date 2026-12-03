import io
import re
from pathlib import Path

import pandas as pd
import requests

URL = "https://hashtagbasketball.com/nba-defense-vs-position"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                         "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"}

OUT_DIR = Path("demo") / "matchups"          # demo\matchups on Windows
POSITIONS = ["PG", "SG", "SF", "PF", "C"]
STATS = ["pts", "fg%", "3pm"]                # add "ft%", "reb", "ast", ... if you want more

# Hashtag codes -> NBA codes (same as your player data / nba_api)
TEAM_FIX = {"GS": "GSW", "NO": "NOP", "NY": "NYK", "PHO": "PHX", "SA": "SAS"}


def _clean(col):
    return re.sub(r"Sort:\s*", "", str(col)).strip().lower()


def _first_decimal(cell):
    """'24.5   119' -> 24.5 (value first, rank after)."""
    m = re.match(r"\s*(\d+\.\d)", str(cell))
    return float(m.group(1)) if m else float("nan")


def _team(cell):
    """'DET   21' -> 'DET', 'NY   14' -> 'NYK'."""
    m = re.match(r"\s*([A-Z]{2,3})", str(cell))
    return TEAM_FIX.get(m.group(1), m.group(1)) if m else None


def fetch_table():
    resp = requests.get(URL, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    for t in pd.read_html(io.StringIO(resp.text)):
        t.columns = [_clean(c) for c in t.columns]
        # the "Position Data" table (150 rows); the Best/Worst Defense tables have 5
        if len(t) >= 100 and "3pm" in t.columns and any(c.startswith("position") for c in t.columns):
            return t
    raise RuntimeError("Could not find the Position Data table (page layout may have changed)")


def build_data():
    df = fetch_table()
    pos_col = next(c for c in df.columns if c.startswith("position"))

    out = {p: {} for p in POSITIONS}
    for _, row in df.iterrows():
        pos = str(row[pos_col]).strip()
        team = _team(row["team"])
        if pos in out and team:
            out[pos][team] = {s: _first_decimal(row[s]) for s in STATS}

    for pos, d in out.items():
        if len(d) != 30:
            raise RuntimeError(f"{pos}: expected 30 teams, got {len(d)}")
        if any(pd.isna(v) for stats in d.values() for v in stats.values()):
            raise RuntimeError(f"{pos}: some values failed to parse (cell format may have changed)")
        if set(d) != set(out["PG"]):
            raise RuntimeError(f"{pos}: team list differs from PG")

    # Hashtag has no "ALL" rows, so ALL = average of the 5 positions
    out["ALL"] = {
        t: {s: sum(out[p][t][s] for p in POSITIONS) / len(POSITIONS) for s in STATS}
        for t in out["PG"]
    }
    return out


def write_csv(data, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        f.write("team, " + ", ".join(STATS) + "\n")
        for team in sorted(data):
            f.write(f"{team}, " + ", ".join(f"{data[team][s]:.2f}" for s in STATS) + "\n")


def main(out_dir=OUT_DIR):
    all_data = build_data()
    for pos in ["ALL"] + POSITIONS:
        out = Path(out_dir) / f"{pos}.csv"
        write_csv(all_data[pos], out)
        print(f"saved {out} ({len(all_data[pos])} teams)")


if __name__ == "__main__":
    main()