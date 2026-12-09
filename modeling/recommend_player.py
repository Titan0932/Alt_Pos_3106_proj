"""Runnable CLI player walkthrough & recommendation demo.

Loads `results/model_bundle.pkl` and the CSV data via `modeling.data_loader`,
then displays a player's main position, verified alternatives, top-K rankings from
all three methods, and side-by-side profile comparisons against role training averages.

Run from the repository root:
    python3 -m modeling.recommend_player --player-name "James Milner"
    python3 -m modeling.recommend_player --player-id 3944 --save results/demo_walkthrough_backup.txt
"""

from __future__ import annotations

import argparse
import pickle
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from modeling.config import (
    PIPELINE_CONFIG_PATH,
    RESULTS_DIR,
    extract_event_per_90_columns,
    feature_display_meta,
    load_config,
    resolve_input_csv,
)
from modeling.data_loader import load_tables
from modeling.scorer import parse_alt_set


REPORT_WIDTH = 76
DEFAULT_MATCH_FEATURE_COUNT = 3
DEFAULT_GAP_FEATURE_COUNT = 3
MAX_AMBIGUOUS_MATCHES_SHOWN = 8

SPLITS_FILENAME = "player_splits.csv"
MODEL_BUNDLE_FILENAME = "model_bundle.pkl"

METHOD_DISPLAY_SECTIONS: tuple[tuple[str, str], ...] = (
    (
        "frequency_baseline",
        "1. Frequency Baseline (training profile count; higher = more common)",
    ),
    (
        "nearest_average_baseline",
        "2. Nearest-Average Baseline (Euclidean distance; smaller = closer)",
    ),
    (
        "random_forest",
        "3. Random Forest (predicted probability; higher = stronger match)",
    ),
)


def format_player_walkthrough(
    player_row: pd.Series,
    bundle: dict[str, Any],
    split_row: pd.Series | None = None,
    top_k: int = 5,
) -> str:
    """Format a human-readable recommendation walkthrough report for one player."""
    models = bundle["models"]
    role_means: pd.DataFrame = bundle["role_feature_means"]
    feature_columns = _resolve_bundle_feature_columns(bundle, player_row)

    player_feature_df = pd.DataFrame([player_row])[feature_columns]
    player_features = player_feature_df.iloc[0]

    player_id = int(player_row["player_id"])
    main_position = str(player_row["main_position"])
    verified_alternatives = sorted(
        parse_alt_set(player_row.get("qualifying_alternatives", ""))
    )

    rankings_by_method = {
        method_key: models[method_key].rank_players(
            player_feature_df, [player_id], top_k=top_k
        )
        for method_key, _ in METHOD_DISPLAY_SECTIONS
    }

    lines = _format_player_header(
        player_row=player_row,
        split_row=split_row,
        verified_alternatives=verified_alternatives,
    )
    lines.extend(
        _format_method_rankings(
            rankings_by_method=rankings_by_method,
            main_position=main_position,
            verified_alternatives=verified_alternatives,
        )
    )

    rf_rankings_df = rankings_by_method.get("random_forest")
    if rf_rankings_df is not None:
        lines.extend(
            _format_profile_comparisons(
                rf_rankings_df=rf_rankings_df,
                player_features=player_features,
                role_means=role_means,
            )
        )

    return "\n".join(lines)


def find_player_row(
    player_combined: pd.DataFrame, player_id: int | None, player_name: str | None
) -> pd.Series:
    """Look up a single player row by exact `player_id` or case-insensitive `player_name`."""
    if player_id is not None:
        matching_rows = player_combined[player_combined["player_id"] == player_id]
        if matching_rows.empty:
            raise ValueError(f"No eligible player found with player_id={player_id}")
        return matching_rows.iloc[0]

    if player_name:
        normalized_query = player_name.casefold()
        normalized_names = player_combined["player_name"].str.casefold()
        matching_rows = player_combined[
            normalized_names.str.contains(normalized_query, na=False, regex=False)
        ]
        if matching_rows.empty:
            raise ValueError(f"No eligible player matching {player_name!r}")
        if len(matching_rows) > 1:
            exact_matches = matching_rows[
                matching_rows["player_name"].str.casefold() == normalized_query
            ]
            if len(exact_matches) == 1:
                return exact_matches.iloc[0]
            choices = ", ".join(
                f"{row.player_name} (ID {row.player_id})"
                for row in matching_rows.head(MAX_AMBIGUOUS_MATCHES_SHOWN).itertuples(
                    index=False
                )
            )
            raise ValueError(
                f"Multiple players matched {player_name!r}: {choices}. Use --player-id."
            )
        return matching_rows.iloc[0]

    raise ValueError("Provide either --player-id or --player-name.")


def _format_player_header(
    player_row: pd.Series,
    split_row: pd.Series | None,
    verified_alternatives: list[str],
) -> list[str]:
    """Build the player summary header block at the top of the walkthrough report."""
    player_id = int(player_row["player_id"])
    player_name = str(player_row["player_name"])
    teams = str(player_row.get("teams", ""))
    main_position = str(player_row["main_position"])
    main_position_minutes = float(player_row.get("main_position_minutes", 0.0))
    total_minutes = float(player_row["minutes_played"])
    split_label = str(split_row["split"]) if split_row is not None else "unknown"

    lines = [
        "=" * REPORT_WIDTH,
        f"PLAYER POSITION RECOMMENDATION WALKTHROUGH: {player_name} (ID: {player_id})",
        "=" * REPORT_WIDTH,
    ]
    if teams:
        lines.append(f"Team(s)                : {teams}")
    lines.extend(
        [
            f"Split                  : {split_label}",
            f"Total outfield minutes : {total_minutes:.1f} min",
            f"Main position          : {main_position} ({main_position_minutes:.1f} min)",
            (
                "Verified alternatives  : "
                f"{', '.join(verified_alternatives) if verified_alternatives else 'None'}"
            ),
            "",
        ]
    )
    return lines


def _format_method_rankings(
    rankings_by_method: dict[str, pd.DataFrame],
    main_position: str,
    verified_alternatives: list[str],
) -> list[str]:
    """Format top-K ranked roles for each recommendation method."""
    lines: list[str] = []
    for method_key, header in METHOD_DISPLAY_SECTIONS:
        rankings = rankings_by_method[method_key]
        lines.append(header)
        for row in rankings.itertuples(index=False):
            tags: list[str] = []
            if row.position == main_position:
                tags.append("MAIN")
            if row.position in verified_alternatives:
                tags.append("VERIFIED ALT - HIT")
            tag_suffix = f"  <-- [{' | '.join(tags)}]" if tags else ""
            lines.append(
                f"   #{row.rank}  {row.position:28s}  score={row.score:7.4f}{tag_suffix}"
            )
        lines.append("")
    return lines


def _format_profile_comparisons(
    rf_rankings_df: pd.DataFrame,
    player_features: pd.Series,
    role_means: pd.DataFrame,
) -> list[str]:
    """Format side-by-side feature comparisons for the Random Forest top-K roles."""
    overall_mean = role_means.mean(axis=0)
    overall_std = role_means.std(axis=0).replace(0, np.nan)

    feature_columns = list(player_features.index)
    label_width = max(
        (len(feature_display_meta(col)[0]) for col in feature_columns),
        default=20,
    )

    lines = [
        "-" * REPORT_WIDTH,
        f"PROFILE COMPARISONS FOR RANDOM FOREST TOP-{len(rf_rankings_df)} (player vs. role training avg)",
        "Note: These show statistical resemblance, not causal proof of future fit.",
        "-" * REPORT_WIDTH,
    ]
    for row in rf_rankings_df.itertuples(index=False):
        role = str(row.position)
        match_features, gap_features = _pick_comparison_features(
            player_features=player_features,
            role_profile=role_means.loc[role],
            overall_mean=overall_mean,
            overall_std=overall_std,
            n_matches=DEFAULT_MATCH_FEATURE_COUNT,
            n_gaps=DEFAULT_GAP_FEATURE_COUNT,
        )
        lines.append(f"#{row.rank} {role} (RF prob = {row.score:.3f}):")
        lines.append("   Closest role matches:")
        for feature_column in match_features:
            label, unit = feature_display_meta(feature_column)
            player_value = player_features[feature_column]
            role_average = role_means.loc[role, feature_column]
            lines.append(
                f"     - {label:{label_width}s}: player {player_value:6.2f}{unit}  vs.  {role} avg {role_average:6.2f}{unit}"
            )
        lines.append("   Largest gaps:")
        for feature_column in gap_features:
            label, unit = feature_display_meta(feature_column)
            player_value = player_features[feature_column]
            role_average = role_means.loc[role, feature_column]
            delta = player_value - role_average
            lines.append(
                f"     - {label:{label_width}s}: player {player_value:6.2f}{unit}  vs.  {role} avg {role_average:6.2f}{unit}  ({delta:+.2f})"
            )
    lines.append("")
    return lines


def _pick_comparison_features(
    player_features: pd.Series,
    role_profile: pd.Series,
    overall_mean: pd.Series,
    overall_std: pd.Series,
    n_matches: int = DEFAULT_MATCH_FEATURE_COUNT,
    n_gaps: int = DEFAULT_GAP_FEATURE_COUNT,
) -> tuple[list[str], list[str]]:
    """Select `n_matches` closest role-strength matches and `n_gaps` largest differences.

    Matches pick the smallest standardized `player_gap` among traits where the
    target role is above the cross-role average (`role_z > 0`), falling back to
    all features if fewer than `n_matches` traits are above average. Gaps pick
    the largest `player_gap` among the remaining stats.
    """
    positive_role_gaps: list[tuple[str, float]] = []
    all_gaps: list[tuple[str, float]] = []
    for feature_column in player_features.index:
        std_value = overall_std[feature_column]
        if pd.isna(std_value) or pd.isna(player_features[feature_column]):
            continue
        role_z = (role_profile[feature_column] - overall_mean[feature_column]) / std_value
        player_gap = float(
            abs((player_features[feature_column] - role_profile[feature_column]) / std_value)
        )
        all_gaps.append((feature_column, player_gap))
        if role_z > 0:
            positive_role_gaps.append((feature_column, player_gap))

    match_pool = positive_role_gaps if len(positive_role_gaps) >= n_matches else all_gaps
    match_pool.sort(key=lambda pair: (pair[1], pair[0]))
    selected_matches = [feature_column for feature_column, _ in match_pool[:n_matches]]
    selected_match_set = set(selected_matches)

    all_gaps.sort(key=lambda pair: (-pair[1], pair[0]))
    selected_gaps = [
        feature_column
        for feature_column, _ in all_gaps
        if feature_column not in selected_match_set
    ][:n_gaps]
    return selected_matches, selected_gaps


def _resolve_bundle_feature_columns(
    bundle: dict[str, Any], player_row: pd.Series
) -> list[str]:
    """Resolve the ordered feature list expected by the saved model bundle."""
    locked_config = bundle.get("locked_config") or {}
    feature_columns = locked_config.get("feature_columns")
    if feature_columns:
        return list(feature_columns)
    role_means = bundle.get("role_feature_means")
    if isinstance(role_means, pd.DataFrame) and len(role_means.columns) > 0:
        return list(role_means.columns)
    return extract_event_per_90_columns(player_row.index)


def _lookup_player_split(
    splits_df: pd.DataFrame | None, player_id: int
) -> pd.Series | None:
    """Return the split assignment row for `player_id`, or `None` if unavailable."""
    if splits_df is None:
        return None
    matching_splits = splits_df[splits_df["player_id"] == player_id]
    if matching_splits.empty:
        return None
    return matching_splits.iloc[0]


def main() -> int:
    """CLI entry point for displaying and optionally saving a player walkthrough."""
    parser = argparse.ArgumentParser(
        description="Interactive player position-recommendation walkthrough."
    )
    parser.add_argument("--player-id", type=int, help="StatsBomb player_id")
    parser.add_argument(
        "--player-name", type=str, help="Player name (or unique substring)"
    )
    parser.add_argument(
        "--input-csv",
        type=Path,
        help="Override path to the extracted player-position stats CSV",
    )
    parser.add_argument("--config", type=Path, default=PIPELINE_CONFIG_PATH)
    parser.add_argument("--results-dir", type=Path, default=RESULTS_DIR)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument(
        "--save", type=Path, help="Optional file path to save the walkthrough text"
    )
    args = parser.parse_args()

    config = load_config(args.config)
    input_csv = resolve_input_csv(config, args.input_csv)
    _, player_combined = load_tables(input_csv, config)

    splits_path = args.results_dir / SPLITS_FILENAME
    splits_df = pd.read_csv(splits_path) if splits_path.exists() else None

    bundle_path = args.results_dir / MODEL_BUNDLE_FILENAME
    if not bundle_path.exists():
        raise FileNotFoundError(
            f"Missing {bundle_path}. Run `python3 -m modeling.train_and_evaluate` first."
        )
    with bundle_path.open("rb") as bundle_file:
        bundle = pickle.load(bundle_file)

    player_row = find_player_row(player_combined, args.player_id, args.player_name)
    split_row = _lookup_player_split(splits_df, int(player_row["player_id"]))

    walkthrough_text = format_player_walkthrough(
        player_row, bundle, split_row=split_row, top_k=args.top_k
    )
    print(walkthrough_text)

    if args.save:
        args.save.parent.mkdir(parents=True, exist_ok=True)
        args.save.write_text(walkthrough_text + "\n", encoding="utf-8")
        print(f"Saved walkthrough backup to {args.save}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
