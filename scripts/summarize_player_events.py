"""Summarize a player's StatsBomb events from a list of match records.

Run from the repository root:
    python scripts/summarize_player_events.py
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MATCHES = PROJECT_ROOT / "wirtz_matches.json"
DEFAULT_EVENTS_DIR = PROJECT_ROOT / "data" / "events"
DEFAULT_OUTPUT = PROJECT_ROOT / "wirtz_events_summary.json"

EVENT_METADATA_KEYS = {
    "id",
    "index",
    "period",
    "timestamp",
    "minute",
    "second",
    "type",
    "possession",
    "possession_team",
    "play_pattern",
    "team",
    "player",
    "position",
    "location",
    "duration",
    "related_events",
}


def load_json(path: Path) -> Any:
    try:
        with path.open(encoding="utf-8") as file:
            return json.load(file)
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Could not read valid JSON from {path}: {error}") from error


def player_event(event: dict[str, Any], player_name: str) -> bool:
    player = event.get("player") or {}
    name = player.get("name")
    return isinstance(name, str) and name.casefold() == player_name.casefold()


def summarize_event(event: dict[str, Any]) -> dict[str, Any]:
    event_type = event.get("type") or {}
    team = event.get("team") or {}
    position = event.get("position") or {}
    summary = {
        "event_id": event.get("id"),
        "index": event.get("index"),
        "period": event.get("period"),
        "minute": event.get("minute"),
        "second": event.get("second"),
        "timestamp": event.get("timestamp"),
        "type": event_type.get("name"),
        "team": team.get("name"),
        "position": position.get("name"),
        "location": event.get("location"),
    }
    if "duration" in event:
        summary["duration"] = event["duration"]

    details = {
        key: value
        for key, value in event.items()
        if key not in EVENT_METADATA_KEYS
    }
    if details:
        summary["details"] = details
    return summary


def summarize_events_by_position(
    events: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    events_by_position: dict[str, list[dict[str, Any]]] = {}
    for event in events:
        event_summary = summarize_event(event)
        position_name = event_summary["position"] or "Unknown"
        events_by_position.setdefault(position_name, []).append(event_summary)

    positions = []
    for position_name, position_events in events_by_position.items():
        event_types = Counter(event["type"] or "Unknown" for event in position_events)
        positions.append(
            {
                "position": position_name,
                "event_count": len(position_events),
                "event_types": dict(sorted(event_types.items())),
                "events": position_events,
            }
        )
    return positions


def summarize_match_records(
    matches: list[dict[str, Any]], events_dir: Path, player_name: str
) -> list[dict[str, Any]]:
    if not isinstance(matches, list):
        raise ValueError("Expected a JSON array of matches")

    summaries = []
    for match in matches:
        match_id = match["match_id"]
        event_path = events_dir / f"{match_id}.json"
        events = load_json(event_path)
        if not isinstance(events, list):
            raise ValueError(f"Expected a JSON array of events in {event_path}")

        player_events = []
        for event in events:
            if not player_event(event, player_name):
                continue
            player_events.append(event)
        positions = summarize_events_by_position(player_events)

        summaries.append(
            {
                "match_id": match_id,
                "match_date": match.get("match_date"),
                "home_team": (match.get("home_team") or {}).get("home_team_name"),
                "away_team": (match.get("away_team") or {}).get("away_team_name"),
                "score": {
                    "home": match.get("home_score"),
                    "away": match.get("away_score"),
                },
                "event_count": sum(position["event_count"] for position in positions),
                "positions": positions,
            }
        )
    return summaries


def summarize_matches(
    matches_path: Path, events_dir: Path, player_name: str
) -> list[dict[str, Any]]:
    matches = load_json(matches_path)
    if not isinstance(matches, list):
        raise ValueError(f"Expected a JSON array of matches in {matches_path}")
    return summarize_match_records(matches, events_dir, player_name)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Summarize a player's events from StatsBomb match event files."
    )
    parser.add_argument("--player", default="Florian Wirtz")
    parser.add_argument(
        "--matches",
        type=Path,
        default=DEFAULT_MATCHES,
        help="JSON file containing match records (default: wirtz_matches.json)",
    )
    parser.add_argument(
        "--events-dir",
        type=Path,
        default=DEFAULT_EVENTS_DIR,
        help="Directory containing match event JSON files (default: data/events/)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Output JSON file (default: wirtz_events_summary.json)",
    )
    args = parser.parse_args()

    try:
        summaries = summarize_matches(args.matches, args.events_dir, args.player)
        args.output.write_text(
            json.dumps(summaries, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    except (KeyError, RuntimeError, ValueError, OSError) as error:
        parser.error(str(error))

    total_events = sum(match["event_count"] for match in summaries)
    print(
        f"Wrote {total_events} events across {len(summaries)} matches to {args.output}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
