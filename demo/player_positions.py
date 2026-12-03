"""Look up NBA API player positions and map them to matchup categories."""

import unicodedata

from nba_api.stats.endpoints import commonplayerinfo
from nba_api.stats.static import players


class PositionUnavailableError(ValueError):
    """The NBA API has no position for a player."""


def _name_key(name):
    normalized = unicodedata.normalize("NFKD", name).casefold()
    return "".join(character for character in normalized if character.isalnum())


def find_player_id(name):
    """Resolve a player by full name without accepting partial matches."""
    key = _name_key(name)
    matches = [player for player in players.get_players()
               if _name_key(player["full_name"]) == key]
    if len(matches) != 1:
        raise ValueError(f"Expected one NBA player named {name!r}, found {len(matches)}.")
    return matches[0]["id"]


def fetch_player_position(player_id):
    """Fetch the NBA API's current position label for one player."""
    info = commonplayerinfo.CommonPlayerInfo(player_id=player_id, timeout=30)
    frames = info.get_data_frames()
    if not frames:
        raise ValueError(f"NBA API returned no player information for {player_id}.")
    frame = frames[0]
    if len(frame) != 1 or "POSITION" not in frame.columns:
        raise ValueError(f"NBA API returned invalid player information for {player_id}.")
    position = frame.iloc[0]["POSITION"]
    if not isinstance(position, str) or not position.strip():
        raise PositionUnavailableError(f"NBA API returned no position for player {player_id}.")
    return position.strip()


def matchup_position(position):
    """Map all NBA position labels to their matchup categories."""
    parts = [part.strip().casefold() for part in position.split("-")]
    categories = {"guard": "G", "forward": "F", "center": "C"}
    if any(part not in categories for part in parts) or len(set(parts)) != len(parts):
        raise ValueError(f"Unsupported NBA position: {position!r}.")
    return "-".join(categories[part] for part in parts)
