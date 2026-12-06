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

# Core outfield event_total_* columns produced by scripts/export_position_stats_to_csv.py.
RAW_EVENT_TOTAL_COLUMNS: list[str] = [
    "event_total_pass",
    "event_total_ball_receipt",
    "event_total_carry",
    "event_total_dribble",
    "event_total_shot",
    "event_total_duel",
    "event_total_dispossessed",
    "event_total_miscontrol",
    "event_total_foul_won",
    "event_total_pressure",
    "event_total_ball_recovery",
    "event_total_clearance",
    "event_total_block",
    "event_total_interception",
    "event_total_dribbled_past",
    "event_total_foul_committed",
]

# Mapping from raw event_total_* column -> per-90 model feature name
PER_90_SOURCE_COLUMNS: list[tuple[str, str]] = [
    (col, col.removeprefix("event_total_") + "_per_90")
    for col in RAW_EVENT_TOTAL_COLUMNS
]

# Exact ordered list of numeric features fed into the models (16 per-90 features).
MODEL_FEATURE_COLUMNS: list[str] = [dest for _, dest in PER_90_SOURCE_COLUMNS]

# Human-readable labels & units for walkthrough explanations
FEATURE_DISPLAY_META: dict[str, tuple[str, str]] = {
    "pass_per_90": ("Passes", "/90"),
    "ball_receipt_per_90": ("Ball receipts", "/90"),
    "carry_per_90": ("Carries", "/90"),
    "dribble_per_90": ("Dribbles", "/90"),
    "shot_per_90": ("Shots", "/90"),
    "duel_per_90": ("Duels", "/90"),
    "dispossessed_per_90": ("Dispossessed", "/90"),
    "miscontrol_per_90": ("Miscontrols", "/90"),
    "foul_won_per_90": ("Fouls won", "/90"),
    "pressure_per_90": ("Pressures", "/90"),
    "ball_recovery_per_90": ("Ball recoveries", "/90"),
    "clearance_per_90": ("Clearances", "/90"),
    "block_per_90": ("Blocks", "/90"),
    "interception_per_90": ("Interceptions", "/90"),
    "dribbled_past_per_90": ("Dribbled past", "/90"),
    "foul_committed_per_90": ("Fouls committed", "/90"),
}


def load_config(path: Path = PIPELINE_CONFIG_PATH) -> dict[str, Any]:
    """Load the pipeline JSON configuration."""
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def resolve_input_csv(config: dict[str, Any], override: Path | None = None) -> Path:
    """Resolve the generated CSV with the extracted data."""
    if override is not None:
        return override
    rel = config.get("input_csv")
    return (PROJECT_ROOT / rel) if rel else DEFAULT_INPUT_CSV


def min_minutes_for_position(position: str, config: dict[str, Any]) -> float:
    """Return the configured minimum season minutes threshold for a position."""
    overrides = config.get("position_min_minutes_overrides", {})
    if position in overrides:
        return float(overrides[position])
    return float(config["default_min_position_minutes"])
