"""Fetch and archive today's NBA starting lineups from RotoWire."""

from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

import pandas as pd
import requests


DEMO_DIR = Path(__file__).resolve().parent
LINEUP_HISTORY_DIR = DEMO_DIR / "lineup_history"
LINEUP_URL = "https://www.rotowire.com/basketball/nba-lineups.php"
LINEUP_COLUMNS = [
    "game_date",
    "captured_at",
    "game_time_et",
    "away_team",
    "home_team",
    "team",
    "opponent",
    "home_away",
    "player",
    "position",
    "lineup_status",
    "source",
]


class _RotoWireLineupParser(HTMLParser):
    """Extract the two teams' listed starters from each RotoWire game card."""

    _VOID_TAGS = {
        "area", "base", "br", "col", "embed", "hr", "img", "input",
        "link", "meta", "param", "source", "track", "wbr",
    }

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.game = None
        self.game_depth = None
        self.list_side = None
        self.list_depth = None
        self.in_inactive_section = False
        self.player = None
        self.player_depth = None
        self.capture = None
        self.games = []

    @staticmethod
    def _classes(attrs):
        return set(dict(attrs).get("class", "").split())

    def _start_capture(self, tag, kind, **context):
        self.capture = {
            "tag": tag,
            "depth": len(self.stack) + 1,
            "kind": kind,
            "context": context,
            "parts": [],
        }

    def _team_side_from_stack(self):
        for frame in reversed(self.stack):
            if frame.get("team_side"):
                return frame["team_side"]
        return None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = set(attrs.get("class", "").split())
        depth = len(self.stack) + 1
        frame = {"tag": tag}

        if tag == "div" and {"lineup", "is-nba"}.issubset(classes):
            self.game = {
                "game_time_et": "",
                "teams": {},
                "starters": {"away": [], "home": []},
                "lineup_status": {"away": "Unknown", "home": "Unknown"},
            }
            self.game_depth = depth

        if self.game is not None:
            if tag == "div" and "lineup__time" in classes:
                self._start_capture(tag, "game_time")
            elif tag == "a" and "lineup__team" in classes:
                frame["team_side"] = (
                    "away" if "is-visit" in classes else
                    "home" if "is-home" in classes else None
                )
            elif tag == "div" and "lineup__abbr" in classes:
                side = self._team_side_from_stack()
                if side:
                    self._start_capture(tag, "team", side=side)
            elif tag == "ul" and "lineup__list" in classes:
                self.list_side = (
                    "away" if "is-visit" in classes else
                    "home" if "is-home" in classes else None
                )
                self.list_depth = depth
                self.in_inactive_section = False
            elif tag == "li" and self.list_side:
                if "lineup__title" in classes:
                    self.in_inactive_section = True
                elif "lineup__status" in classes:
                    self._start_capture(tag, "status", side=self.list_side)
                elif (
                    "lineup__player" in classes
                    and not self.in_inactive_section
                    and len(self.game["starters"][self.list_side]) < 5
                ):
                    self.player = {"position": "", "name": ""}
                    self.player_depth = depth
            elif self.player is not None:
                if tag == "div" and "lineup__pos" in classes:
                    self._start_capture(tag, "position")
                elif tag == "a":
                    player_name = attrs.get("title", "").strip()
                    if player_name:
                        self.player["name"] = player_name
                    else:
                        self._start_capture(tag, "player_name")

        if tag.lower() not in self._VOID_TAGS:
            self.stack.append(frame)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag.lower() not in self._VOID_TAGS:
            self.handle_endtag(tag)

    def handle_data(self, data):
        if self.capture is not None:
            self.capture["parts"].append(data)

    def _finish_capture(self):
        capture = self.capture
        value = " ".join("".join(capture["parts"]).split())
        if capture["kind"] == "game_time" and self.game is not None:
            self.game["game_time_et"] = value
        elif capture["kind"] == "team" and self.game is not None:
            self.game["teams"][capture["context"]["side"]] = value.upper()
        elif capture["kind"] == "status" and self.game is not None:
            self.game["lineup_status"][capture["context"]["side"]] = value
        elif capture["kind"] == "position" and self.player is not None:
            self.player["position"] = value.upper()
        elif capture["kind"] == "player_name" and self.player is not None:
            self.player["name"] = value
        self.capture = None

    def handle_endtag(self, tag):
        depth = len(self.stack)
        if (
            self.capture is not None
            and self.capture["tag"] == tag
            and self.capture["depth"] == depth
        ):
            self._finish_capture()

        if (
            tag == "li"
            and self.player is not None
            and self.player_depth == depth
        ):
            if not self.player["name"] or not self.player["position"]:
                raise ValueError("RotoWire returned a starter without a name or position.")
            self.game["starters"][self.list_side].append(self.player)
            self.player = None
            self.player_depth = None

        if tag == "ul" and self.list_depth == depth:
            self.list_side = None
            self.list_depth = None
            self.in_inactive_section = False

        if tag == "div" and self.game is not None and self.game_depth == depth:
            if {"away", "home"}.issubset(self.game["teams"]):
                self.games.append(self.game)
            self.game = None
            self.game_depth = None

        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index]["tag"] == tag:
                del self.stack[index:]
                break


def parse_lineups(html, game_date=None, captured_at=None):
    """Parse RotoWire's HTML into one row per listed starter."""
    now = datetime.now().astimezone()
    game_date = game_date or now.date().isoformat()
    captured_at = captured_at or now.isoformat(timespec="seconds")

    parser = _RotoWireLineupParser()
    parser.feed(html)
    parser.close()

    rows = []
    for game in parser.games:
        teams = game["teams"]
        for side in ("away", "home"):
            team = teams[side]
            opponent_side = "home" if side == "away" else "away"
            opponent = teams[opponent_side]
            for starter in game["starters"][side]:
                rows.append({
                    "game_date": game_date,
                    "captured_at": captured_at,
                    "game_time_et": game["game_time_et"],
                    "away_team": teams["away"],
                    "home_team": teams["home"],
                    "team": team,
                    "opponent": opponent,
                    "home_away": side,
                    "player": starter["name"],
                    "position": starter["position"],
                    "lineup_status": game["lineup_status"][side],
                    "source": LINEUP_URL,
                })

    if not rows:
        raise ValueError("No starting lineups were found in the RotoWire response.")
    return pd.DataFrame(rows, columns=LINEUP_COLUMNS)


def fetch_daily_lineups():
    """Fetch and parse the current day's RotoWire lineup page."""
    response = requests.get(
        LINEUP_URL,
        headers={"User-Agent": "Mozilla/5.0 (compatible; NBA lineup research)"},
        timeout=30,
    )
    response.raise_for_status()
    return parse_lineups(response.text)


def save_daily_lineups(lineups, history_dir=LINEUP_HISTORY_DIR):
    """Append a fetched snapshot to that date's CSV archive."""
    if lineups.empty or "game_date" not in lineups.columns:
        raise ValueError("Cannot archive an empty lineup dataset.")

    dates = lineups["game_date"].dropna().unique()
    if len(dates) != 1:
        raise ValueError("A daily lineup archive must contain exactly one game date.")

    history_dir = Path(history_dir)
    history_dir.mkdir(parents=True, exist_ok=True)
    output_path = history_dir / f"{dates[0]}.csv"
    lineups.to_csv(
        output_path,
        mode="a",
        header=not output_path.exists(),
        index=False,
        encoding="utf-8",
    )
    return output_path


def main():
    lineups = fetch_daily_lineups()
    output_path = save_daily_lineups(lineups)
    print(f"Archived {len(lineups)} starters to {output_path}")
    print(lineups[
        ["game_time_et", "team", "opponent", "position", "player", "lineup_status"]
    ].to_string(index=False))


if __name__ == "__main__":
    main()