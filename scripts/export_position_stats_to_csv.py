"""Export per-player, per-position stats from team JSON reports to CSV.

Run from the repository root:
    python scripts/export_position_stats_to_csv.py
"""

import argparse
import csv
import json
import re
import unicodedata
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT_DIR = PROJECT_ROOT / "premier_league_2015_16_position_stats"
DEFAULT_OUTPUT = PROJECT_ROOT / "premier_league_2015_16_player_position_stats.csv"

BASE_COLUMNS = [
    "competition",
    "season",
    "team",
    "player_id",
    "player_name",
    "position",
    "minutes_played",
    "event_count_total",
    "event_count_per_90",
]


def load_json(path: Path) -> Any:
    try:
        with path.open(encoding="utf-8") as file:
            return json.load(file)
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Could not read valid JSON from {path}: {error}") from error


def event_type_slug(event_type: str) -> str:
    ascii_name = (
        unicodedata.normalize("NFKD", event_type)
        .encode("ascii", "ignore")
        .decode("ascii")
    )
    slug = re.sub(r"[^a-z0-9]+", "_", ascii_name.casefold()).strip("_")
    if not slug:
        raise ValueError(f"Event type {event_type!r} cannot form a CSV column name")
    return slug


def collect_rows(input_dir: Path) -> tuple[list[dict[str, Any]], list[str]]:
    files = sorted(input_dir.glob("*.json"))
    if not files:
        raise ValueError(f"No team JSON files found in {input_dir}")

    rows = []
    event_types = set()
    seen_rows = set()
    for path in files:
        report = load_json(path)
        required_report_fields = ("competition", "season", "team", "players")
        if not isinstance(report, dict) or any(
            field not in report for field in required_report_fields
        ):
            raise ValueError(f"Missing team report fields in {path}")
        if not isinstance(report["players"], list):
            raise ValueError(f"Expected a players array in {path}")

        for player in report["players"]:
            for position in player.get("positions", []):
                position_name = position["position"]
                row_key = (report["team"], player["player_id"], position_name)
                if row_key in seen_rows:
                    raise ValueError(
                        f"Duplicate team/player/position entry in {path}: {row_key}"
                    )
                seen_rows.add(row_key)

                total = position["total"]
                per_90 = position["per_90"]
                total_types = total.get("event_types", {})
                per_90_types = per_90.get("event_types", {})
                if sum(total_types.values()) != total["event_count"]:
                    raise ValueError(
                        f"Event type counts do not match for {player['player_name']} "
                        f"in {position_name} ({path})"
                    )
                event_types.update(total_types)
                event_types.update(per_90_types)
                rows.append(
                    {
                        "competition": report["competition"],
                        "season": report["season"],
                        "team": report["team"],
                        "player_id": player["player_id"],
                        "player_name": player["player_name"],
                        "position": position_name,
                        "minutes_played": position["minutes_played"],
                        "event_count_total": total["event_count"],
                        "event_count_per_90": per_90["event_count"],
                        "_total_event_types": total_types,
                        "_per_90_event_types": per_90_types,
                    }
                )

    return rows, sorted(event_types)


def build_columns(event_types: list[str]) -> list[str]:
    slugs = {}
    slug_sources = {}
    for event_type in event_types:
        slug = event_type_slug(event_type)
        if slug in slug_sources and slug_sources[slug] != event_type:
            raise ValueError(
                f"Event types {slug_sources[slug]!r} and {event_type!r} "
                f"produce the same CSV column name"
            )
        slug_sources[slug] = event_type
        slugs[event_type] = slug

    total_columns = [f"event_total_{slugs[event_type]}" for event_type in event_types]
    per_90_columns = [
        f"event_per_90_{slugs[event_type]}" for event_type in event_types
    ]
    return BASE_COLUMNS + total_columns + per_90_columns


def write_csv(rows: list[dict[str, Any]], event_types: list[str], output: Path) -> None:
    columns = build_columns(event_types)
    with output.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            csv_row = {column: row[column] for column in BASE_COLUMNS}
            total_types = row["_total_event_types"]
            per_90_types = row["_per_90_event_types"]
            for event_type in event_types:
                slug = event_type_slug(event_type)
                csv_row[f"event_total_{slug}"] = total_types.get(event_type, 0)
                csv_row[f"event_per_90_{slug}"] = per_90_types.get(event_type, 0)
            writer.writerow(csv_row)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Export per-player, per-position reports to a wide numeric CSV."
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=DEFAULT_INPUT_DIR,
        help="Directory containing team position-stat JSON files",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="CSV output path",
    )
    args = parser.parse_args()

    try:
        rows, event_types = collect_rows(args.input_dir)
        write_csv(rows, event_types, args.output)
    except (KeyError, RuntimeError, ValueError, OSError) as error:
        parser.error(str(error))

    print(
        f"Wrote {len(rows)} player-position rows and {len(event_types)} event "
        f"features to {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
