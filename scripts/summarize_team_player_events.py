"""Summarize a player's events across every game played by a team.

Run from the repository root:
    python scripts/summarize_team_player_events.py
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from summarize_player_events import load_json, summarize_match_records


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_OUTPUT = PROJECT_ROOT / "bayer_leverkusen_wirtz_events_summary.json"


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


def select_team_matches(
    matches: list[dict[str, Any]], team_name: str
) -> list[dict[str, Any]]:
    team_matches = [
        match
        for match in matches
        if (match.get("home_team") or {}).get("home_team_name") == team_name
        or (match.get("away_team") or {}).get("away_team_name") == team_name
    ]
    return sorted(
        team_matches,
        key=lambda match: (match.get("match_date", ""), match["match_id"]),
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Summarize a player's events across all matches for a team."
    )
    parser.add_argument("--team", default="Bayer Leverkusen")
    parser.add_argument("--player", default="Florian Wirtz")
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
        help="Output JSON file (default: bayer_leverkusen_wirtz_events_summary.json)",
    )
    args = parser.parse_args()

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
        matches = load_json(matches_path)
        if not isinstance(matches, list):
            raise ValueError(f"Expected a JSON array of matches in {matches_path}")
        team_matches = select_team_matches(matches, args.team)
        if not team_matches:
            raise ValueError(
                f"No matches found for {args.team!r} in "
                f"{args.competition!r} {args.season!r}"
            )

        summaries = summarize_match_records(
            team_matches, args.data_dir / "events", args.player
        )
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
