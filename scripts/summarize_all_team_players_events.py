"""Summarize every lineup-listed player's events across a team's matches.

Run from the repository root:
    python scripts/summarize_all_team_players_events.py
"""

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

from summarize_player_events import load_json, summarize_events_by_position


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_OUTPUT = PROJECT_ROOT / "bayer_leverkusen_all_players_events_summary.json"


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


def get_team_players(
    matches: list[dict[str, Any]], lineups_dir: Path, team_name: str
) -> dict[int, str]:
    players = {}
    for match in matches:
        lineup_path = lineups_dir / f"{match['match_id']}.json"
        teams = load_json(lineup_path)
        team_lineup = next(
            (team for team in teams if team.get("team_name") == team_name), None
        )
        if team_lineup is None:
            raise ValueError(f"Could not find {team_name!r} in {lineup_path}")
        for player in team_lineup.get("lineup", []):
            players[player["player_id"]] = player["player_name"]
    return players


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Summarize every lineup-listed player's events for a team's matches."
    )
    parser.add_argument("--team", default="Bayer Leverkusen")
    parser.add_argument("--competition", default="1. Bundesliga")
    parser.add_argument("--season", default="2023/2024")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help="StatsBomb data directory (default: repository data/)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Output JSON file (default: bayer_leverkusen_all_players_events_summary.json)",
    )
    args = parser.parse_args()
    started_at = time.perf_counter()

    try:
        competitions = load_json(args.data_dir / "competitions.json")
        competition_id, season_id = find_competition_season(
            competitions, args.competition, args.season
        )
        matches_path = (
            args.data_dir
            / "matches"
            / str(competition_id)
            / f"{season_id}.json"
        )
        all_matches = load_json(matches_path)
        if not isinstance(all_matches, list):
            raise ValueError(f"Expected a JSON array of matches in {matches_path}")

        matches = [
            match
            for match in all_matches
            if (match.get("home_team") or {}).get("home_team_name") == args.team
            or (match.get("away_team") or {}).get("away_team_name") == args.team
        ]
        matches.sort(key=lambda match: (match.get("match_date", ""), match["match_id"]))
        if not matches:
            raise ValueError(
                f"No matches found for {args.team!r} in "
                f"{args.competition!r} {args.season!r}"
            )

        players = get_team_players(matches, args.data_dir / "lineups", args.team)
        player_summaries = {
            player_id: {
                "player_id": player_id,
                "player_name": player_name,
                "event_count": 0,
                "matches": [],
            }
            for player_id, player_name in sorted(
                players.items(), key=lambda entry: entry[1].casefold()
            )
        }

        for match in matches:
            event_path = args.data_dir / "events" / f"{match['match_id']}.json"
            events = load_json(event_path)
            if not isinstance(events, list):
                raise ValueError(f"Expected a JSON array of events in {event_path}")

            match_events = {player_id: [] for player_id in players}
            for event in events:
                player_id = (event.get("player") or {}).get("id")
                if player_id in match_events:
                    match_events[player_id].append(event)

            for player_id, player_summary in player_summaries.items():
                positions = summarize_events_by_position(match_events[player_id])
                event_count = sum(position["event_count"] for position in positions)
                player_summary["event_count"] += event_count
                player_summary["matches"].append(
                    {
                        "match_id": match["match_id"],
                        "match_date": match.get("match_date"),
                        "home_team": (match.get("home_team") or {}).get(
                            "home_team_name"
                        ),
                        "away_team": (match.get("away_team") or {}).get(
                            "away_team_name"
                        ),
                        "score": {
                            "home": match.get("home_score"),
                            "away": match.get("away_score"),
                        },
                        "event_count": event_count,
                        "positions": positions,
                    }
                )

        report = {
            "team": args.team,
            "competition": args.competition,
            "season": args.season,
            "match_count": len(matches),
            "player_count": len(player_summaries),
            "players": list(player_summaries.values()),
        }
        args.output.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    except (KeyError, RuntimeError, ValueError, OSError) as error:
        parser.error(str(error))

    total_events = sum(player["event_count"] for player in report["players"])
    elapsed_seconds = time.perf_counter() - started_at
    print(
        f"Wrote {total_events} player events for {report['player_count']} players "
        f"across {report['match_count']} matches to {args.output}",
        file=sys.stderr,
    )
    print(f"Elapsed time: {elapsed_seconds:.3f} seconds")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
