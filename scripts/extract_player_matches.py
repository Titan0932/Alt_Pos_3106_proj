"""Export matches a player appeared in from StatsBomb open-data JSON files.

Run from any directory:
    python scripts/extract_player_matches.py --output wirtz_matches.json
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any


DEFAULT_DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def load_json(path: Path) -> Any:
    try:
        with path.open(encoding="utf-8") as file:
            return json.load(file)
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Could not read valid JSON from {path}: {error}") from error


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


def player_appeared(lineup: list[dict[str, Any]], player_name: str) -> bool:
    target = player_name.casefold()
    for team in lineup:
        for player in team.get("lineup", []):
            names = (player.get("player_name"), player.get("player_nickname"))
            if any(name and name.casefold() == target for name in names):
                if player.get("positions"):
                    return True
    return False


def extract_matches(
    data_dir: Path,
    player_name: str,
    competition_name: str,
    season_name: str,
) -> list[dict[str, Any]]:
    competitions = load_json(data_dir / "competitions.json")
    competition_id, season_id = find_competition_season(
        competitions, competition_name, season_name
    )
    matches_path = data_dir / "matches" / str(competition_id) / f"{season_id}.json"
    matches = load_json(matches_path)

    appearances = []
    for match in matches:
        lineup_path = data_dir / "lineups" / f"{match['match_id']}.json"
        lineup = load_json(lineup_path)
        if player_appeared(lineup, player_name):
            appearances.append(match)

    return sorted(
        appearances,
        key=lambda match: (match["match_date"], match["match_id"]),
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Export matches a player appeared in from StatsBomb JSON data."
    )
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
        help="Output JSON file (default: print JSON to stdout)",
    )
    args = parser.parse_args()

    try:
        matches = extract_matches(
            args.data_dir, args.player, args.competition, args.season
        )
    except (KeyError, RuntimeError, ValueError) as error:
        parser.error(str(error))

    rendered = json.dumps(matches, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        try:
            args.output.write_text(rendered, encoding="utf-8")
        except OSError as error:
            parser.error(f"Could not write output to {args.output}: {error}")
        print(f"Wrote {len(matches)} matches to {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
