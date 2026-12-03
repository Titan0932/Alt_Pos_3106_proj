"""Aggregate event counts by player position, including per-90 rates.

Position minutes are calculated from lineup position intervals, while event
counts come from the all-player event summary. A position is retained when the
player's season minutes there meet the league-wide median for that position.

Run from the repository root:
    python scripts/aggregate_player_position_stats.py
"""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
from typing import Any

from summarize_player_events import load_json


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = PROJECT_ROOT / "bayer_leverkusen_all_players_events_summary.json"
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_OUTPUT = PROJECT_ROOT / "bayer_leverkusen_position_stats.json"


def parse_clock_seconds(clock: str, context: str) -> int:
    try:
        minutes_text, seconds_text = clock.split(":")
        minutes = int(minutes_text)
        seconds = int(seconds_text)
    except (AttributeError, ValueError) as error:
        raise ValueError(f"Invalid match clock {clock!r} in {context}") from error
    if seconds >= 60 or minutes < 0 or seconds < 0:
        raise ValueError(f"Invalid match clock {clock!r} in {context}")
    return minutes * 60 + seconds


def get_match_end_seconds(events_path: Path) -> int:
    events = load_json(events_path)
    if not isinstance(events, list) or not events:
        raise ValueError(f"Cannot determine match end from {events_path}")

    half_ends = [
        event
        for event in events
        if (event.get("type") or {}).get("name") == "Half End"
    ]
    end_events = half_ends or events
    try:
        return max(
            int(event["minute"]) * 60 + int(event["second"]) for event in end_events
        )
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"Cannot determine match end from {events_path}") from error


def find_competition_season(
    competitions: list[dict[str, Any]], competition_name: str, season_name: str
) -> tuple[int, int]:
    for competition in competitions:
        if (
            competition.get("competition_name") == competition_name
            and competition.get("season_name") == season_name
        ):
            return competition["competition_id"], competition["season_id"]
    raise ValueError(
        f"Could not find season {season_name!r} in competition {competition_name!r}"
    )


def calculate_league_position_medians(
    data_dir: Path, competition_name: str, season_name: str
) -> dict[str, float]:
    competitions = load_json(data_dir / "competitions.json")
    competition_id, season_id = find_competition_season(
        competitions, competition_name, season_name
    )
    matches_path = (
        data_dir / "matches" / str(competition_id) / f"{season_id}.json"
    )
    matches = load_json(matches_path)
    if not isinstance(matches, list):
        raise ValueError(f"Expected a JSON array of matches in {matches_path}")

    player_position_seconds: dict[tuple[str, int, str], int] = defaultdict(int)
    for match in matches:
        lineup_path = data_dir / "lineups" / f"{match['match_id']}.json"
        lineups = load_json(lineup_path)
        if not isinstance(lineups, list):
            raise ValueError(f"Expected a JSON array of teams in {lineup_path}")
        match_end = get_match_end_seconds(
            data_dir / "events" / f"{match['match_id']}.json"
        )
        for team in lineups:
            team_name = team["team_name"]
            for player in team.get("lineup", []):
                for interval in player.get("positions", []):
                    position_name = interval.get("position") or "Unknown"
                    start = parse_clock_seconds(
                        interval["from"],
                        f"{lineup_path} player {player['player_id']}",
                    )
                    end = (
                        parse_clock_seconds(
                            interval["to"],
                            f"{lineup_path} player {player['player_id']}",
                        )
                        if interval.get("to") is not None
                        else match_end
                    )
                    if end < start:
                        raise ValueError(
                            f"Position interval ends before it starts in {lineup_path} "
                            f"for player {player['player_id']}"
                        )
                    player_position_seconds[
                        (team_name, player["player_id"], position_name)
                    ] += end - start

    samples_by_position: dict[str, list[int]] = defaultdict(list)
    for (_, _, position_name), seconds in player_position_seconds.items():
        if seconds > 0:
            samples_by_position[position_name].append(seconds)
    if not samples_by_position:
        raise ValueError(
            f"No played position intervals found for {competition_name} {season_name}"
        )
    return {
        position_name: float(median(seconds_by_player))
        for position_name, seconds_by_player in samples_by_position.items()
    }


def aggregate_position_data(
    report: dict[str, Any], data_dir: Path
) -> dict[int, dict[str, dict[str, Any]]]:
    player_ids = {player["player_id"] for player in report["players"]}
    stats: dict[int, dict[str, dict[str, Any]]] = {
        player_id: {} for player_id in player_ids
    }

    for player in report["players"]:
        for match in player["matches"]:
            for position in match.get("positions", []):
                position_name = position.get("position") or "Unknown"
                position_stats = stats[player["player_id"]].setdefault(
                    position_name,
                    {"seconds": 0, "event_count": 0, "event_types": Counter()},
                )
                event_types = position.get("event_types", {})
                if sum(event_types.values()) != position.get("event_count", 0):
                    raise ValueError(
                        f"Event type counts do not match for player "
                        f"{player['player_name']!r}, match {match['match_id']}, "
                        f"position {position_name!r}"
                    )
                position_stats["event_count"] += position["event_count"]
                position_stats["event_types"].update(event_types)

    for match_id in {
        match["match_id"]
        for player in report["players"]
        for match in player["matches"]
    }:
        lineup_path = data_dir / "lineups" / f"{match_id}.json"
        lineups = load_json(lineup_path)
        team_lineup = next(
            (team for team in lineups if team.get("team_name") == report["team"]),
            None,
        )
        if team_lineup is None:
            raise ValueError(f"Could not find team {report['team']!r} in {lineup_path}")

        match_end = get_match_end_seconds(data_dir / "events" / f"{match_id}.json")
        for player in team_lineup.get("lineup", []):
            player_id = player["player_id"]
            if player_id not in player_ids:
                continue
            for interval in player.get("positions", []):
                position_name = interval.get("position") or "Unknown"
                start = parse_clock_seconds(
                    interval["from"], f"{lineup_path} player {player_id}"
                )
                end = (
                    parse_clock_seconds(
                        interval["to"], f"{lineup_path} player {player_id}"
                    )
                    if interval.get("to") is not None
                    else match_end
                )
                if end < start:
                    raise ValueError(
                        f"Position interval ends before it starts in {lineup_path} "
                        f"for player {player_id}"
                    )
                position_stats = stats[player_id].setdefault(
                    position_name,
                    {"seconds": 0, "event_count": 0, "event_types": Counter()},
                )
                position_stats["seconds"] += end - start

    return stats


def build_player_stats(
    players: list[dict[str, Any]],
    position_data: dict[int, dict[str, dict[str, Any]]],
    minimum_seconds_by_position: dict[str, float],
) -> list[dict[str, Any]]:
    result = []
    for player in players:
        positions = []
        for position_name, stats in sorted(
            position_data[player["player_id"]].items()
        ):
            seconds = stats["seconds"]
            minimum_seconds = minimum_seconds_by_position.get(position_name)
            if minimum_seconds is None or seconds < minimum_seconds:
                continue
            event_types = dict(sorted(stats["event_types"].items()))
            total = {
                "event_count": stats["event_count"],
                "event_types": event_types,
            }
            per_90 = None
            if seconds > 0:
                rate = 90 * 60 / seconds
                per_90 = {
                    "event_count": round(stats["event_count"] * rate, 2),
                    "event_types": {
                        event_type: round(count * rate, 2)
                        for event_type, count in event_types.items()
                    },
                }
            positions.append(
                {
                    "position": position_name,
                    "minutes_played": round(seconds / 60, 2),
                    "minutes_played_seconds": seconds,
                    "total": total,
                    "per_90": per_90,
                }
            )
        result.append(
            {
                "player_id": player["player_id"],
                "player_name": player["player_name"],
                "positions": positions,
            }
        )
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Aggregate each player's event counts by position and per 90 minutes."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_INPUT,
        help="All-player event summary JSON (default: repository summary file)",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help="StatsBomb data directory for lineup minutes (default: data/)",
    )
    parser.add_argument(
        "--position-medians",
        type=Path,
        help=(
            "Optional JSON map of position names to median season minutes in seconds; "
            "computed from the full competition season when omitted"
        ),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Output JSON file (default: bayer_leverkusen_position_stats.json)",
    )
    args = parser.parse_args()

    try:
        report = load_json(args.input)
        if not isinstance(report, dict) or not isinstance(report.get("players"), list):
            raise ValueError(f"Expected an all-player summary JSON object in {args.input}")
        if args.position_medians:
            median_data = load_json(args.position_medians)
            if not isinstance(median_data, dict) or not median_data:
                raise ValueError(
                    f"Expected a non-empty position median map in {args.position_medians}"
                )
            minimum_seconds_by_position = {
                position: float(seconds) for position, seconds in median_data.items()
            }
        else:
            minimum_seconds_by_position = calculate_league_position_medians(
                args.data_dir, report["competition"], report["season"]
            )
        position_data = aggregate_position_data(report, args.data_dir)
        result = {
            "team": report.get("team"),
            "competition": report.get("competition"),
            "season": report.get("season"),
            "match_count": report.get("match_count"),
            "player_count": len(report["players"]),
            "minimum_position_minutes": {
                position: round(seconds / 60, 2)
                for position, seconds in sorted(minimum_seconds_by_position.items())
            },
            "minimum_position_minutes_basis": (
                "median season minutes per team-player-position across the full league"
            ),
            "per_90_basis": "lineup minutes spent at each position",
            "players": build_player_stats(
                report["players"], position_data, minimum_seconds_by_position
            ),
        }
        args.output.write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    except (KeyError, RuntimeError, ValueError, OSError) as error:
        parser.error(str(error))

    print(f"Wrote position aggregates for {len(result['players'])} players to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
