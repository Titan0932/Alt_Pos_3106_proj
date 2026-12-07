"""Load and prepare training and evaluation tables from the extracted stats CSV.

Reads the player-position CSV produced by the extractor (`input_csv` in config)
and builds two tables, both populated with the per-90 `MODEL_FEATURE_COLUMNS`:
  1. `position_totals`: one row per qualifying `(player_id, position)` that
     passes the role and minimum-minute rules in `configs/pipeline_config.json`.
  2. `player_combined`: one aggregated row per player appearing in
     `position_totals`, recording their `main_position`, minute-based
     qualifying/supported alternative positions, total raw event counts, and
     season-wide per-90 feature rates.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from modeling.config import (
    MODEL_FEATURE_COLUMNS,
    RAW_EVENT_TOTAL_COLUMNS,
    min_alternative_minutes_for_position,
    min_minutes_for_position,
)

REQUIRED_METADATA_COLUMNS: frozenset[str] = frozenset(
    {"player_id", "player_name", "position", "minutes_played"}
)
TEAM_COLUMN_CANDIDATES: tuple[str, ...] = ("teams", "team")
PLAYER_COMBINED_METADATA_COLUMNS: tuple[str, ...] = (
    "player_id",
    "player_name",
    "teams",
    "main_position",
    "main_position_minutes",
    "minutes_played",
    "qualifying_alternatives",
    "supported_alternatives",
    "has_qualifying_alternative",
    "has_supported_alternative",
    "only_unsupported_alternatives",
)


def load_tables(
    csv_path: Path, config: dict[str, Any]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Read the extracted CSV and return `(position_totals, player_combined)`.

    Both returned DataFrames include all 16 per-90 `MODEL_FEATURE_COLUMNS`.

    Args:
        csv_path: Path to the extracted player-position statistics CSV.
        config: Loaded pipeline configuration dictionary.

    Returns:
        A `(position_totals, player_combined)` tuple of DataFrames.

    Raises:
        ValueError: If `csv_path` is missing any required metadata or event columns,
            or if `minutes_played` is not strictly positive.
    """
    active_rows = _load_and_clean_csv(csv_path)
    position_totals = _filter_qualifying_positions(active_rows, config)
    if not set(MODEL_FEATURE_COLUMNS).issubset(position_totals.columns):
        position_totals = _add_per_90_columns(position_totals)

    player_combined = _add_per_90_columns(
        _build_player_combined_table(active_rows, position_totals, config)
    )
    return position_totals, player_combined


def _add_per_90_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Attach all 16 per-90 `MODEL_FEATURE_COLUMNS` (`90.0 * raw / minutes_played`)."""
    required_columns = {"minutes_played", *RAW_EVENT_TOTAL_COLUMNS}
    missing_columns = required_columns.difference(df.columns)
    if missing_columns:
        raise ValueError(
            f"Missing required columns for per-90 calculation: {sorted(missing_columns)}"
        )

    minutes_played = df["minutes_played"].astype(float).to_numpy()
    if not np.all(minutes_played > 0):
        raise ValueError("minutes_played must be strictly positive for all rows")

    per_90_multiplier = 90.0 / minutes_played
    per_90_columns = {
        feature_column: df[raw_column].astype(float).to_numpy() * per_90_multiplier
        for raw_column, feature_column in zip(
            RAW_EVENT_TOTAL_COLUMNS, MODEL_FEATURE_COLUMNS
        )
    }
    return df.assign(**per_90_columns)


def _load_and_clean_csv(csv_path: Path) -> pd.DataFrame:
    """Load the CSV, verify required columns, drop zero-minute rows, and coerce event totals."""
    raw_stats = pd.read_csv(csv_path)

    required_columns = REQUIRED_METADATA_COLUMNS.union(RAW_EVENT_TOTAL_COLUMNS)
    missing_columns = required_columns.difference(raw_stats.columns)
    if missing_columns:
        raise ValueError(
            f"Input CSV {csv_path} is missing required columns: {sorted(missing_columns)}"
        )

    active_rows = raw_stats[raw_stats["minutes_played"] > 0].copy()
    for column in RAW_EVENT_TOTAL_COLUMNS:
        active_rows[column] = active_rows[column].fillna(0.0).astype(float)
    for column in MODEL_FEATURE_COLUMNS:
        if column in active_rows.columns:
            active_rows[column] = active_rows[column].fillna(0.0).astype(float)

    return active_rows


def _filter_qualifying_positions(
    active_rows: pd.DataFrame, config: dict[str, Any]
) -> pd.DataFrame:
    """Keep player-position rows matching the configured role and minute thresholds."""
    dropped_positions = set(config["dropped_positions"])
    supported_positions = [
        position
        for position in active_rows["position"].astype(str).unique()
        if position not in dropped_positions
    ]
    supported_rows = active_rows[
        active_rows["position"].astype(str).isin(supported_positions)
    ]

    # Precompute the minimum-minute threshold once per supported position.
    min_minutes_by_position = {
        position: min_minutes_for_position(position, config)
        for position in supported_positions
    }
    required_minutes = supported_rows["position"].astype(str).map(
        min_minutes_by_position
    )
    qualifying_rows = supported_rows[
        supported_rows["minutes_played"].astype(float) >= required_minutes
    ]

    return qualifying_rows.sort_values(["player_id", "position"]).reset_index(
        drop=True
    )


def _build_player_combined_table(
    active_rows: pd.DataFrame,
    position_totals: pd.DataFrame,
    config: dict[str, Any],
) -> pd.DataFrame:
    """Aggregate all played roles into one profile row per qualifying player.

    Uses `active_rows` (not just `position_totals`) for qualifying players so
    total season minutes, summed event counts, and unsupported alternative roles
    still reflect every role the player played.
    """
    qualifying_player_ids = set(position_totals["player_id"].astype(int))
    if not qualifying_player_ids:
        columns = [*PLAYER_COMBINED_METADATA_COLUMNS, *RAW_EVENT_TOTAL_COLUMNS]
        return pd.DataFrame(columns=columns)

    dropped_positions = set(config["dropped_positions"])
    team_column = _resolve_team_column(active_rows)

    qualifying_player_rows = active_rows[
        active_rows["player_id"].isin(qualifying_player_ids)
    ]
    combined_rows = [
        _summarize_player(
            int(player_id),
            player_rows,
            dropped_positions=dropped_positions,
            config=config,
            team_column=team_column,
        )
        for player_id, player_rows in qualifying_player_rows.groupby("player_id")
    ]

    return (
        pd.DataFrame(combined_rows)
        .sort_values("player_id")
        .reset_index(drop=True)
    )


def _summarize_player(
    player_id: int,
    player_rows: pd.DataFrame,
    *,
    dropped_positions: set[str],
    config: dict[str, Any],
    team_column: str | None,
) -> dict[str, Any]:
    """Collapse all position rows for a single player into one summary dict."""
    # Main position is the supported role with the most minutes; alphabetical order breaks ties.
    rows_by_minutes = player_rows.sort_values(
        ["minutes_played", "position"], ascending=[False, True]
    )
    supported_rows = rows_by_minutes[
        ~rows_by_minutes["position"].astype(str).isin(dropped_positions)
    ]
    primary_row = supported_rows.iloc[0]

    main_position = str(primary_row["position"])
    main_position_minutes = round(float(primary_row["minutes_played"]), 2)
    total_minutes = round(float(player_rows["minutes_played"].sum()), 2)

    # Qualifying alternatives are non-main roles meeting the configured per-position minute floor.
    alternative_rows = rows_by_minutes[rows_by_minutes["position"] != main_position]
    required_alt_minutes = alternative_rows["position"].astype(str).map(
        lambda pos: min_alternative_minutes_for_position(pos, config)
    )
    qualifying_alt_mask = (
        alternative_rows["minutes_played"].astype(float) >= required_alt_minutes
    )
    qualifying_alternatives = sorted(
        set(alternative_rows.loc[qualifying_alt_mask, "position"].astype(str))
    )
    supported_alternatives = [
        position
        for position in qualifying_alternatives
        if position not in dropped_positions
    ]

    has_qualifying_alternative = bool(qualifying_alternatives)
    has_supported_alternative = bool(supported_alternatives)

    summary: dict[str, Any] = {
        "player_id": player_id,
        "player_name": str(primary_row["player_name"]),
        "teams": _join_unique_teams(player_rows, team_column),
        "main_position": main_position,
        "main_position_minutes": main_position_minutes,
        "minutes_played": total_minutes,
        "qualifying_alternatives": "|".join(qualifying_alternatives),
        "supported_alternatives": "|".join(supported_alternatives),
        "has_qualifying_alternative": int(has_qualifying_alternative),
        "has_supported_alternative": int(has_supported_alternative),
        "only_unsupported_alternatives": int(
            has_qualifying_alternative and not has_supported_alternative
        ),
    }
    for column in RAW_EVENT_TOTAL_COLUMNS:
        summary[column] = float(player_rows[column].sum())

    return summary


def _resolve_team_column(df: pd.DataFrame) -> str | None:
    """Return the first supported team column name present in `df`, if any."""
    for candidate in TEAM_COLUMN_CANDIDATES:
        if candidate in df.columns:
            return candidate
    return None


def _join_unique_teams(player_rows: pd.DataFrame, team_column: str | None) -> str:
    """Extract unique team names across a player's rows as a sorted pipe-delimited string."""
    if team_column is None:
        return ""

    unique_teams: set[str] = set()
    for raw_entry in player_rows[team_column].dropna().astype(str):
        for team_name in raw_entry.split("|"):
            if team_name:
                unique_teams.add(team_name)
    return "|".join(sorted(unique_teams))
