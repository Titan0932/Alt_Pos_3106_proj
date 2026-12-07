"""Shared paths, feature definitions, and config loader for the modeling pipeline."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIGS_DIR = PROJECT_ROOT / "configs"
RESULTS_DIR = PROJECT_ROOT / "results"

PIPELINE_CONFIG_PATH = CONFIGS_DIR / "pipeline_config.json"
MANUAL_TEST_PLAYERS_PATH = CONFIGS_DIR / "manual_test_players.json"
DEFAULT_INPUT_CSV = PROJECT_ROOT / "premier_league_2015_16_player_position_stats.csv"

# Single source of truth for the stats used by the models.
# Replace this list with `EVENT_TYPES` from `scripts/functions.py` once its CSV is ready;
# spaces are normalized to underscores automatically when building CSV column names.
SELECTED_EVENTS: list[str] = [
    "pass",
    "ball_receipt",
    "carry",
    "dribble",
    "shot",
    "duel",
    "dispossessed",
    "miscontrol",
    "foul_won",
    "pressure",
    "ball_recovery",
    "clearance",
    "block",
    "interception",
    "dribbled_past",
    "foul_committed",
]

EVENT_TOTAL_PREFIX = "event_total_"
EVENT_PER_90_PREFIX = "event_per_90_"


def _event_slug(event_name: str) -> str:
    """Normalize an event name (e.g., 'pass attempt' -> 'pass_attempt')."""
    return event_name.strip().lower().replace(" ", "_")


RAW_EVENT_TOTAL_COLUMNS: list[str] = [
    f"{EVENT_TOTAL_PREFIX}{_event_slug(name)}" for name in SELECTED_EVENTS
]

# Exact ordered list of numeric features fed into the models.
MODEL_FEATURE_COLUMNS: list[str] = [
    f"{EVENT_PER_90_PREFIX}{_event_slug(name)}" for name in SELECTED_EVENTS
]

# Optional pretty display labels for walkthrough output; any new event added to
# SELECTED_EVENTS falls back automatically to a title-cased label with "/90".
_DISPLAY_LABEL_OVERRIDES: dict[str, str] = {
    "pass": "Passes",
    "ball_receipt": "Ball receipts",
    "carry": "Carries",
    "dribble": "Dribbles",
    "shot": "Shots",
    "duel": "Duels",
    "dispossessed": "Dispossessed",
    "miscontrol": "Miscontrols",
    "foul_won": "Fouls won",
    "pressure": "Pressures",
    "ball_recovery": "Ball recoveries",
    "clearance": "Clearances",
    "block": "Blocks",
    "interception": "Interceptions",
    "dribbled_past": "Dribbled past",
    "foul_committed": "Fouls committed",
}

FEATURE_DISPLAY_META: dict[str, tuple[str, str]] = {
    f"{EVENT_PER_90_PREFIX}{_event_slug(name)}": (
        _DISPLAY_LABEL_OVERRIDES.get(
            _event_slug(name), _event_slug(name).replace("_", " ").capitalize()
        ),
        "/90",
    )
    for name in SELECTED_EVENTS
}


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
