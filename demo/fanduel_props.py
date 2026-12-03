"""Fetch and archive RotoWire's FanDuel NBA points props."""

import json
import re
import unicodedata
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

import pandas as pd
import requests


DEMO_DIR = Path(__file__).resolve().parent
PROP_HISTORY_DIR = DEMO_DIR / "fanduel_prop_history"
FANDUEL_PROPS_URL = "https://www.rotowire.com/betting/nba/player-props.php?book=fanduel"
PROP_COLUMNS = [
    "game_date",
    "captured_at",
    "player",
    "team",
    "opponent",
    "points_line",
    "over_odds",
    "under_odds",
    "source",
]


class _ScriptParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.scripts = []
        self.current_script = None

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            self.current_script = []

    def handle_data(self, data):
        if self.current_script is not None:
            self.current_script.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.current_script is not None:
            self.scripts.append("".join(self.current_script))
            self.current_script = None


def _number_or_none(value, field, player):
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"Invalid FanDuel {field} for {player}: {value!r}."
        ) from exc
    if not pd.notna(number):
        return None
    if field.endswith("odds"):
        if not number.is_integer():
            raise ValueError(f"FanDuel American odds must be whole numbers: {value!r}.")
        return int(number)
    return number


def normalize_player_name(name):
    """Create a stable name key for joining RotoWire lineup and prop rows."""
    normalized = unicodedata.normalize("NFKD", str(name)).casefold()
    return "".join(character for character in normalized if character.isalnum())


def parse_fanduel_points_props(html, expected_date=None, captured_at=None):
    """Extract Points market rows from the page's embedded table data."""
    parser = _ScriptParser()
    parser.feed(html)
    parser.close()

    point_script = None
    for script in parser.scripts:
        prop_match = re.search(r'\bconst\s+prop\s*=\s*["\']([^"\']+)["\']', script)
        if prop_match and prop_match.group(1).casefold() == "pts":
            point_script = script
            break
    if point_script is None:
        raise ValueError("FanDuel Points market data was not found on the RotoWire page.")

    date_match = re.search(
        r'\bconst\s+dayNBA\s*=\s*["\'](\d{4}-\d{2}-\d{2})["\']',
        point_script,
    )
    if date_match is None:
        raise ValueError("The FanDuel Points market did not include a game date.")
    game_date = date_match.group(1)
    if expected_date is not None and game_date != expected_date:
        raise ValueError(
            f"FanDuel props are for {game_date}, but lineups are for {expected_date}."
        )

    settings_start = point_script.find("const settings")
    if settings_start < 0:
        raise ValueError("FanDuel Points table settings were not found.")
    data_match = re.search(r"\bdata\s*:\s*", point_script[settings_start:])
    if data_match is None:
        raise ValueError("FanDuel Points table data was not found.")

    data_start = settings_start + data_match.end()
    try:
        records, _ = json.JSONDecoder().raw_decode(point_script[data_start:])
    except json.JSONDecodeError as exc:
        raise ValueError("FanDuel Points table data was not valid JSON.") from exc
    if not isinstance(records, list):
        raise ValueError("FanDuel Points table data must be a list.")

    captured_at = captured_at or datetime.now().astimezone().isoformat(timespec="seconds")
    rows = []
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("FanDuel Points table contains a malformed player row.")
        name = str(record.get("name", "")).strip()
        team = str(record.get("team", "")).strip().upper()
        if not name or not team:
            raise ValueError("FanDuel Points table contains a row without a player or team.")

        opponent = str(record.get("opp") or "").strip().lstrip("@").upper()
        rows.append({
            "game_date": game_date,
            "captured_at": captured_at,
            "player": name,
            "team": team,
            "opponent": opponent,
            "points_line": _number_or_none(record.get("fanduel_pts"), "line", name),
            "over_odds": _number_or_none(record.get("fanduel_ptsOver"), "over odds", name),
            "under_odds": _number_or_none(record.get("fanduel_ptsUnder"), "under odds", name),
            "source": FANDUEL_PROPS_URL,
        })

    if not rows:
        raise ValueError("The FanDuel Points market contained no player rows.")
    return pd.DataFrame(rows, columns=PROP_COLUMNS)


def fetch_fanduel_points_props(expected_date=None):
    """Fetch the current FanDuel points props page and parse its embedded data."""
    response = requests.get(
        FANDUEL_PROPS_URL,
        headers={"User-Agent": "Mozilla/5.0 (compatible; NBA points projection)"},
        timeout=30,
    )
    response.raise_for_status()
    return parse_fanduel_points_props(response.text, expected_date=expected_date)


def save_daily_fanduel_props(props, history_dir=PROP_HISTORY_DIR):
    """Append this FanDuel points-props snapshot to the date-specific CSV."""
    if props.empty or "game_date" not in props.columns:
        raise ValueError("Cannot archive an empty FanDuel props dataset.")

    dates = props["game_date"].dropna().unique()
    if len(dates) != 1:
        raise ValueError("A daily FanDuel props archive must contain exactly one game date.")

    history_dir = Path(history_dir)
    history_dir.mkdir(parents=True, exist_ok=True)
    output_path = history_dir / f"{dates[0]}.csv"
    props.to_csv(
        output_path,
        mode="a",
        header=not output_path.exists(),
        index=False,
        encoding="utf-8",
    )
    return output_path
