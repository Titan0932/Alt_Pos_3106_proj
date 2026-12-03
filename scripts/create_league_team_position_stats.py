"""Create one position-stats JSON per team for a competition season.

Run from the repository root:
    python scripts/create_league_team_position_stats.py
"""

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path
from typing import Any

from aggregate_player_position_stats import calculate_league_position_medians


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "premier_league_2015_16_position_stats"
TEAM_SUMMARIZER = PROJECT_ROOT / "scripts" / "summarize_all_team_players_events.py"
POSITION_AGGREGATOR = PROJECT_ROOT / "scripts" / "aggregate_player_position_stats.py"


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


def team_slug(team_name: str) -> str:
    ascii_name = (
        unicodedata.normalize("NFKD", team_name)
        .encode("ascii", "ignore")
        .decode("ascii")
    )
    return re.sub(r"[^a-z0-9]+", "-", ascii_name.casefold()).strip("-")


def run_script(command: list[str]) -> None:
    subprocess.run(command, cwd=PROJECT_ROOT, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Create a position-stats JSON file for every team in a season."
    )
    parser.add_argument("--competition", default="Premier League")
    parser.add_argument("--season", default="2015/2016")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help="StatsBomb data directory (default: repository data/)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Directory for team JSON files (default: premier_league_2015_16_position_stats/)",
    )
    args = parser.parse_args()
    started_at = time.perf_counter()
    data_dir = args.data_dir.resolve()
    output_dir = args.output_dir.resolve()

    try:
        competitions = load_json(data_dir / "competitions.json")
        competition_id, season_id = find_competition_season(
            competitions, args.competition, args.season
        )
        matches_path = (
            data_dir / "matches" / str(competition_id) / f"{season_id}.json"
        )
        matches = load_json(matches_path)
        if not isinstance(matches, list):
            raise ValueError(f"Expected a JSON array of matches in {matches_path}")

        teams = sorted(
            {
                team_name
                for match in matches
                for team_name in (
                    (match.get("home_team") or {}).get("home_team_name"),
                    (match.get("away_team") or {}).get("away_team_name"),
                )
                if team_name
            },
            key=str.casefold,
        )
        if not teams:
            raise ValueError(f"No teams found in {matches_path}")

        output_dir.mkdir(parents=True, exist_ok=True)
        slugs = [team_slug(team) for team in teams]
        if len(set(slugs)) != len(slugs):
            raise ValueError("Team names produce duplicate output filenames")

        with tempfile.TemporaryDirectory(prefix="team-position-stats-") as temp_dir:
            temp_path = Path(temp_dir)
            summary_path = temp_path / "team_events_summary.json"
            median_path = temp_path / "position_medians.json"
            position_medians = calculate_league_position_medians(
                data_dir, args.competition, args.season
            )
            median_path.write_text(
                json.dumps(position_medians, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            for index, team in enumerate(teams, start=1):
                output_path = output_dir / f"{team_slug(team)}.json"
                print(f"[{index}/{len(teams)}] {team}", flush=True)

                run_script(
                    [
                        sys.executable,
                        str(TEAM_SUMMARIZER),
                        "--team",
                        team,
                        "--competition",
                        args.competition,
                        "--season",
                        args.season,
                        "--data-dir",
                        str(data_dir),
                        "--output",
                        str(summary_path),
                    ]
                )
                run_script(
                    [
                        sys.executable,
                        str(POSITION_AGGREGATOR),
                        "--input",
                        str(summary_path),
                        "--data-dir",
                        str(data_dir),
                        "--position-medians",
                        str(median_path),
                        "--output",
                        str(output_path),
                    ]
                )
    except (
        KeyError,
        RuntimeError,
        ValueError,
        OSError,
        subprocess.CalledProcessError,
    ) as error:
        parser.error(str(error))

    elapsed_seconds = time.perf_counter() - started_at
    print(
        f"Created {len(teams)} team files in {output_dir} "
        f"({elapsed_seconds:.2f} seconds)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
