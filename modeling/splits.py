"""Deterministic player-grouped train / CV / general-test / manual-test splits.

Reads the extracted player-position CSV via `modeling.data_loader` and writes
`results/player_splits.csv` with one row per qualifying player:
  - Every row belonging to the same `player_id` lands in the exact same split
    and cross-validation fold (zero player leakage).
  - Manual-test players are loaded from `configs/manual_test_players.json`
    (edit that JSON anytime and re-run `python3 -m modeling.splits`).

Run from the repository root:
    python3 -m modeling.splits
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedKFold, train_test_split

from modeling.config import (
    MANUAL_TEST_PLAYERS_PATH,
    PIPELINE_CONFIG_PATH,
    RESULTS_DIR,
    load_config,
    resolve_input_csv,
)
from modeling.data_loader import load_tables

SPLITS_FILENAME = "player_splits.csv"
SPLIT_DEVELOPMENT = "development"
SPLIT_GENERAL_TEST = "general_test"
SPLIT_MANUAL_TEST = "manual_test"
UNASSIGNED_FOLD = -1
RARE_LABEL_BUCKET = "__other__"
DEFAULT_MANUAL_PLAYER_COUNT = 6

PREFERRED_MANUAL_ROLES: tuple[str, ...] = (
    "Right Back",
    "Left Back",
    "Left Center Back",
    "Left Defensive Midfield",
    "Center Attacking Midfield",
    "Right Wing",
    "Left Wing",
    "Center Forward",
    "Right Center Midfield",
)


def create_player_splits(
    input_csv: Path,
    results_dir: Path,
    manual_path: Path,
    config: dict[str, Any],
    regenerate_manual: bool = False,
) -> pd.DataFrame:
    """Assign every qualifying player to a split and CV fold, then save to CSV.

    Args:
        input_csv: Path to the extracted player-position statistics CSV.
        results_dir: Directory where `player_splits.csv` will be written.
        manual_path: Path to the JSON file listing reserved manual-test players.
        config: Loaded pipeline configuration dictionary.
        regenerate_manual: If True, overwrite `manual_path` with freshly selected players.

    Returns:
        DataFrame with columns `player_id`, `player_name`, `main_position`,
        `split`, and `fold` (sorted by `player_id`).
    """
    seed = int(config["random_seed"])
    general_test_fraction = float(config["general_test_fraction"])
    num_folds = int(config["cv_folds"])

    _, player_combined = load_tables(input_csv, config)

    manual_player_ids = load_or_create_manual_players(
        player_combined,
        manual_path,
        seed=seed,
        regenerate=regenerate_manual,
    )
    manual_id_set = set(manual_player_ids)

    manual_test_players = player_combined[
        player_combined["player_id"].isin(manual_id_set)
    ]
    remaining_players = _exclude_player_ids(player_combined, manual_id_set)

    test_stratify_labels = _group_rare_labels(
        remaining_players["main_position"], min_count=2
    )
    development_players, general_test_players = train_test_split(
        remaining_players,
        test_size=general_test_fraction,
        random_state=seed,
        stratify=test_stratify_labels,
    )

    development_folds = _assign_cv_folds(
        development_players, num_folds=num_folds, seed=seed
    )

    records = [
        *_build_split_records(
            development_players, SPLIT_DEVELOPMENT, folds=development_folds
        ),
        *_build_split_records(
            general_test_players.sort_values("player_id"), SPLIT_GENERAL_TEST
        ),
        *_build_split_records(
            manual_test_players.sort_values("player_id"), SPLIT_MANUAL_TEST
        ),
    ]
    splits_df = pd.DataFrame(records).sort_values("player_id").reset_index(drop=True)
    _validate_no_player_leakage(splits_df)

    results_dir.mkdir(parents=True, exist_ok=True)
    splits_df.to_csv(results_dir / SPLITS_FILENAME, index=False)
    return splits_df


def load_or_create_manual_players(
    player_combined: pd.DataFrame,
    manual_path: Path,
    seed: int,
    default_count: int = DEFAULT_MANUAL_PLAYER_COUNT,
    regenerate: bool = False,
) -> list[int]:
    """Load reserved manual-test player IDs from JSON, or auto-generate the file."""
    if manual_path.exists() and not regenerate:
        return _read_manual_player_ids(manual_path, player_combined)

    selected_players = _auto_select_manual_players(
        player_combined, count=default_count, seed=seed
    )
    payload = {
        "description": (
            "Editable list of reserved manual-test players (held out from training and "
            "general test). Modify `players` and re-run `python3 -m modeling.splits`."
        ),
        "seed": seed,
        "players": selected_players,
    }
    manual_path.parent.mkdir(parents=True, exist_ok=True)
    manual_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return [int(entry["player_id"]) for entry in selected_players]


def _read_manual_player_ids(
    manual_path: Path, player_combined: pd.DataFrame
) -> list[int]:
    """Parse manual-test player IDs from JSON and verify every ID exists in the dataset."""
    payload = json.loads(manual_path.read_text(encoding="utf-8"))
    entries = payload.get("players", payload) if isinstance(payload, dict) else payload

    manual_player_ids = [
        int(entry["player_id"] if isinstance(entry, dict) else entry)
        for entry in entries
    ]
    available_player_ids = set(player_combined["player_id"].astype(int))
    unknown_ids = [
        player_id
        for player_id in manual_player_ids
        if player_id not in available_player_ids
    ]
    if unknown_ids:
        raise ValueError(
            f"Manual-test player IDs not found in player_combined: {unknown_ids}"
        )

    return manual_player_ids


def _auto_select_manual_players(
    player_combined: pd.DataFrame, count: int, seed: int
) -> list[dict[str, Any]]:
    """Deterministically pick versatile players spread across distinct main positions."""
    rng = np.random.default_rng(seed)
    candidates = player_combined[
        player_combined["has_supported_alternative"] == 1
    ].copy()

    selected_rows: list[pd.Series] = []
    selected_ids: set[int] = set()

    # First pass: pick up to one player per preferred role for positional diversity.
    for role in PREFERRED_MANUAL_ROLES:
        if len(selected_rows) >= count:
            break

        unselected_candidates = _exclude_player_ids(candidates, selected_ids)
        role_pool = unselected_candidates[
            unselected_candidates["main_position"] == role
        ].sort_values("player_id")
        if role_pool.empty:
            continue

        chosen_index = int(rng.integers(0, len(role_pool)))
        chosen_row = role_pool.iloc[chosen_index]
        selected_rows.append(chosen_row)
        selected_ids.add(int(chosen_row["player_id"]))

    # Fallback: fill any remaining slots in deterministic player_id order.
    if len(selected_rows) < count:
        slots_remaining = count - len(selected_rows)
        fallback_pool = _exclude_player_ids(candidates, selected_ids).sort_values(
            "player_id"
        )
        for _, player_row in fallback_pool.head(slots_remaining).iterrows():
            selected_rows.append(player_row)
            selected_ids.add(int(player_row["player_id"]))

    return [
        {
            "player_id": int(player_row["player_id"]),
            "player_name": str(player_row["player_name"]),
            "teams": str(player_row.get("teams", "")),
            "main_position": str(player_row["main_position"]),
            "qualifying_alternatives": str(player_row["qualifying_alternatives"]),
            "notes": (
                "Auto-reserved across distinct main roles; edit this JSON anytime "
                "and re-run modeling.splits"
            ),
        }
        for player_row in selected_rows
    ]


def _group_rare_labels(labels: pd.Series, min_count: int) -> pd.Series:
    """Merge labels appearing fewer than `min_count` times into a shared bucket.

    Prevents stratified splitters from failing when a rare main position has
    fewer players than the number of splits or folds.
    """
    label_counts = labels.value_counts()
    has_enough_samples = labels.map(label_counts) >= min_count
    return labels.where(has_enough_samples, RARE_LABEL_BUCKET)


def _assign_cv_folds(
    development_players: pd.DataFrame, num_folds: int, seed: int
) -> np.ndarray:
    """Assign each development player to a stratified cross-validation fold index."""
    cv_stratify_labels = _group_rare_labels(
        development_players["main_position"], min_count=num_folds
    )
    fold_splitter = StratifiedKFold(
        n_splits=num_folds, shuffle=True, random_state=seed
    )
    fold_assignments = np.full(len(development_players), UNASSIGNED_FOLD, dtype=int)
    for fold_index, (_, validation_indices) in enumerate(
        fold_splitter.split(development_players, cv_stratify_labels)
    ):
        fold_assignments[validation_indices] = fold_index
    return fold_assignments


def _build_split_records(
    players_df: pd.DataFrame,
    split_name: str,
    folds: Iterable[int] | None = None,
) -> list[dict[str, Any]]:
    """Format player rows into output records for `player_splits.csv`."""
    fold_values = (
        list(folds) if folds is not None else [UNASSIGNED_FOLD] * len(players_df)
    )
    return [
        {
            "player_id": int(row.player_id),
            "player_name": row.player_name,
            "main_position": row.main_position,
            "split": split_name,
            "fold": int(fold_index),
        }
        for row, fold_index in zip(players_df.itertuples(index=False), fold_values)
    ]


def _exclude_player_ids(
    players_df: pd.DataFrame, excluded_ids: set[int]
) -> pd.DataFrame:
    """Return a copy of `players_df` with any players in `excluded_ids` removed."""
    keep_row = [
        player_id not in excluded_ids for player_id in players_df["player_id"]
    ]
    return players_df[keep_row].copy()


def _validate_no_player_leakage(splits_df: pd.DataFrame) -> None:
    """Verify every player appears once and no player is shared across splits."""
    if splits_df["player_id"].duplicated().any():
        raise ValueError("Duplicate player_id entries detected in player splits.")

    split_id_sets = {
        split_name: set(
            splits_df.loc[splits_df["split"] == split_name, "player_id"]
        )
        for split_name in (SPLIT_DEVELOPMENT, SPLIT_GENERAL_TEST, SPLIT_MANUAL_TEST)
    }
    development_ids = split_id_sets[SPLIT_DEVELOPMENT]
    general_test_ids = split_id_sets[SPLIT_GENERAL_TEST]
    manual_test_ids = split_id_sets[SPLIT_MANUAL_TEST]

    if not (
        development_ids.isdisjoint(general_test_ids)
        and development_ids.isdisjoint(manual_test_ids)
        and general_test_ids.isdisjoint(manual_test_ids)
    ):
        raise ValueError("Player leakage detected: overlapping player IDs across splits.")


def main() -> int:
    """CLI entry point for generating `results/player_splits.csv`."""
    parser = argparse.ArgumentParser(
        description="Create deterministic player-grouped splits and CV folds."
    )
    parser.add_argument(
        "--input-csv",
        type=Path,
        help="Override path to the extracted player-position stats CSV",
    )
    parser.add_argument("--results-dir", type=Path, default=RESULTS_DIR)
    parser.add_argument(
        "--manual-players", type=Path, default=MANUAL_TEST_PLAYERS_PATH
    )
    parser.add_argument("--config", type=Path, default=PIPELINE_CONFIG_PATH)
    parser.add_argument("--regenerate-manual", action="store_true")
    args = parser.parse_args()

    config = load_config(args.config)
    input_csv = resolve_input_csv(config, args.input_csv)
    splits_df = create_player_splits(
        input_csv,
        args.results_dir,
        args.manual_players,
        config,
        regenerate_manual=args.regenerate_manual,
    )

    output_path = args.results_dir / SPLITS_FILENAME
    print(f"Wrote {len(splits_df)} player split assignments to {output_path}")
    for split_name, split_rows in splits_df.groupby("split"):
        print(f"  {split_name:14s}: {len(split_rows):3d} players")
    print(f"Manual test players file: {args.manual_players}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
