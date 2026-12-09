"""Shared paths, event column prefix helpers, and config loader for the modeling pipeline."""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIGS_DIR = PROJECT_ROOT / "configs"
RESULTS_DIR = PROJECT_ROOT / "results"

PIPELINE_CONFIG_PATH = CONFIGS_DIR / "pipeline_config.json"
MANUAL_TEST_PLAYERS_PATH = CONFIGS_DIR / "manual_test_players.json"
DEFAULT_INPUT_CSV = PROJECT_ROOT / "extracted" / "player_data.csv"

# Column prefixes used to identify event statistics dynamically from the CSV.
EVENT_PREFIX = "event_"
EVENT_TOTAL_PREFIX = "event_total_"
EVENT_PER_90_PREFIX = "event_per_90_"


def is_event_total_column(column: str) -> bool:
    """Return True if `column` is a raw event-total column (`event_total_*`)."""
    return column.startswith(EVENT_TOTAL_PREFIX) and len(column) > len(EVENT_TOTAL_PREFIX)


def is_event_per_90_column(column: str) -> bool:
    """Return True if `column` is a per-90 event feature column (`event_per_90_*`)."""
    return column.startswith(EVENT_PER_90_PREFIX) and len(column) > len(EVENT_PER_90_PREFIX)


def is_event_column(column: str) -> bool:
    """Return True if `column` is an event-total or event-per-90 column."""
    return is_event_total_column(column) or is_event_per_90_column(column)


def extract_event_total_columns(columns: Iterable[str]) -> list[str]:
    """Return all `event_total_*` columns in their original order."""
    return [str(col) for col in columns if is_event_total_column(str(col))]


def extract_event_per_90_columns(columns: Iterable[str]) -> list[str]:
    """Return all `event_per_90_*` columns in their original order."""
    return [str(col) for col in columns if is_event_per_90_column(str(col))]


def total_to_per_90_column(total_column: str) -> str:
    """Map an `event_total_<slug>` column name to `event_per_90_<slug>`."""
    if not is_event_total_column(total_column):
        raise ValueError(
            f"Expected column starting with {EVENT_TOTAL_PREFIX!r}, got {total_column!r}"
        )
    slug = total_column.removeprefix(EVENT_TOTAL_PREFIX)
    return f"{EVENT_PER_90_PREFIX}{slug}"


def per_90_to_total_column(per_90_column: str) -> str:
    """Map an `event_per_90_<slug>` column name to `event_total_<slug>`."""
    if not is_event_per_90_column(per_90_column):
        raise ValueError(
            f"Expected column starting with {EVENT_PER_90_PREFIX!r}, got {per_90_column!r}"
        )
    slug = per_90_column.removeprefix(EVENT_PER_90_PREFIX)
    return f"{EVENT_TOTAL_PREFIX}{slug}"


def feature_display_meta(feature_column: str) -> tuple[str, str]:
    """Derive a human-readable `(label, unit)` pair for any event feature column."""
    if is_event_per_90_column(feature_column):
        slug = feature_column.removeprefix(EVENT_PER_90_PREFIX)
        unit = "/90"
    elif is_event_total_column(feature_column):
        slug = feature_column.removeprefix(EVENT_TOTAL_PREFIX)
        unit = ""
    else:
        slug = feature_column
        unit = ""

    raw_label = slug.replace("_", " ").strip()
    if any(ch.isupper() for ch in raw_label):
        label = raw_label
    else:
        label = raw_label.capitalize()
    return label, unit


def load_config(path: Path = PIPELINE_CONFIG_PATH) -> dict[str, Any]:
    """Load the pipeline JSON configuration."""
    with path.open(encoding="utf-8") as config_file:
        return json.load(config_file)


def resolve_input_csv(config: dict[str, Any], override: Path | None = None) -> Path:
    """Resolve the extracted stats CSV path.

    Priority order: explicit `override` path, then `config["input_csv"]`
    (resolved relative to `PROJECT_ROOT`), and finally `DEFAULT_INPUT_CSV`.
    """
    if override is not None:
        return override
    configured_csv = config.get("input_csv")
    return (PROJECT_ROOT / configured_csv) if configured_csv else DEFAULT_INPUT_CSV


def min_minutes_for_position(position: str, config: dict[str, Any]) -> float:
    """Return the configured minimum season minutes threshold for a position."""
    overrides = config.get("position_min_minutes_overrides", {})
    if position in overrides:
        return float(overrides[position])
    return float(config["default_min_position_minutes"])


def min_alternative_minutes_for_position(position: str, config: dict[str, Any]) -> float:
    """Return the configured minimum minutes for a position to count as a qualifying alternative."""
    overrides = config.get("position_min_minutes_overrides", {})
    if position in overrides:
        return float(overrides[position])
    return float(config["alternative_min_minutes"])
