"""Train, tune via 5-fold player-grouped CV, and evaluate all 3 position recommenders.

Reads the extracted player-position CSV (`input_csv` in `configs/pipeline_config.json`)
via `modeling.data_loader` and uses the player-grouped splits in `results/player_splits.csv`.

Run from the repository root:
    python3 -m modeling.train_and_evaluate
"""

from __future__ import annotations

import argparse
import functools
import itertools
import json
import pickle
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from modeling.config import (
    PIPELINE_CONFIG_PATH,
    RESULTS_DIR,
    extract_event_per_90_columns,
    load_config,
    resolve_input_csv,
)
from modeling.data_loader import load_tables
from modeling.models import (
    BaseRecommender,
    FrequencyBaseline,
    NearestAverageBaseline,
    RandomForestRecommender,
)
from modeling.scorer import score_rankings

SPLIT_DEVELOPMENT = "development"
SPLIT_GENERAL_TEST = "general_test"
SPLIT_MANUAL_TEST = "manual_test"

SPLITS_FILENAME = "player_splits.csv"
MODEL_BUNDLE_FILENAME = "model_bundle.pkl"
LOCKED_CONFIG_FILENAME = "locked_config.json"
CV_TUNING_FILENAME = "cv_tuning_results.csv"
CV_COMPARISON_FILENAME = "cv_method_comparison.csv"
RF_IMPORTANCES_FILENAME = "rf_feature_importances.csv"

UNLIMITED_DEPTH_SORT_KEY = 10_000


def run_cv_for_model(
    position_totals: pd.DataFrame,
    player_combined: pd.DataFrame,
    splits_df: pd.DataFrame,
    config: dict[str, Any],
    model_factory: Callable[[], BaseRecommender],
    sample_weight_mode: str = "none",
    feature_columns: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Run player-grouped K-fold cross-validation on development players and return summary."""
    num_folds = int(config["cv_folds"])
    top_k = int(config["top_k"])
    model_features = (
        list(feature_columns)
        if feature_columns is not None
        else extract_event_per_90_columns(position_totals.columns)
    )

    development_splits = splits_df[splits_df["split"] == SPLIT_DEVELOPMENT]
    fold_rankings: list[pd.DataFrame] = []
    fold_eval_tables: list[pd.DataFrame] = []
    fold_supported_sets: list[set[str]] = []

    for fold_index in range(num_folds):
        train_player_ids = set(
            development_splits.loc[development_splits["fold"] != fold_index, "player_id"]
        )
        validation_player_ids = set(
            development_splits.loc[development_splits["fold"] == fold_index, "player_id"]
        )
        if not train_player_ids.isdisjoint(validation_player_ids):
            raise ValueError(f"Player leakage detected in fold {fold_index}!")

        train_positions = position_totals[
            position_totals["player_id"].isin(train_player_ids)
        ].copy()
        validation_players = player_combined[
            player_combined["player_id"].isin(validation_player_ids)
        ].copy()

        train_features = train_positions[model_features]
        train_labels = train_positions["position"]
        validation_features = validation_players[model_features]
        sample_weights = _make_sample_weight(train_positions, sample_weight_mode)

        model = model_factory()
        model.fit(train_features, train_labels, sample_weight=sample_weights)
        fold_ranks = model.rank_players(
            validation_features, validation_players["player_id"], top_k=top_k
        )

        fold_rankings.append(fold_ranks)
        fold_eval_tables.append(validation_players)
        fold_supported_sets.append(set(train_labels.unique()))

    pooled_rankings = pd.concat(fold_rankings, ignore_index=True)
    pooled_eval = pd.concat(fold_eval_tables, ignore_index=True)
    common_supported_roles = set.intersection(*fold_supported_sets)

    summary, _, _ = score_rankings(
        pooled_rankings,
        pooled_eval,
        supported_roles=common_supported_roles,
        alt_column="qualifying_alternatives",
        top_k=top_k,
    )
    return summary


def run_pipeline(
    input_csv: Path,
    results_dir: Path,
    config: dict[str, Any],
) -> dict[str, Any]:
    """Tune via 5-fold CV, refit on the development split, evaluate held-out splits, and save artifacts."""
    results_dir.mkdir(parents=True, exist_ok=True)

    position_totals, player_combined = load_tables(input_csv, config)
    feature_columns = extract_event_per_90_columns(position_totals.columns)
    splits_path = results_dir / SPLITS_FILENAME
    if not splits_path.exists():
        raise FileNotFoundError(
            f"Missing {splits_path}. Run `python3 -m modeling.splits` first."
        )
    splits_df = pd.read_csv(splits_path)

    top_k = int(config["top_k"])
    print(
        f"Loaded {len(position_totals)} training rows ({position_totals['position'].nunique()} roles), "
        f"{len(player_combined)} players, and {len(feature_columns)} per-90 features from {input_csv.name}"
    )

    # 1. Baselines on 5-fold CV.
    print("Running 5-fold player-grouped CV on development players...")
    frequency_cv = run_cv_for_model(
        position_totals,
        player_combined,
        splits_df,
        config,
        FrequencyBaseline,
        feature_columns=feature_columns,
    )
    nearest_average_cv = run_cv_for_model(
        position_totals,
        player_combined,
        splits_df,
        config,
        NearestAverageBaseline,
        feature_columns=feature_columns,
    )

    # 2. Tune Random Forest grid on 5-fold CV.
    best_rf_params, tuning_results_df, best_rf_cv = _tune_random_forest_grid(
        position_totals=position_totals,
        player_combined=player_combined,
        splits_df=splits_df,
        config=config,
        feature_columns=feature_columns,
    )
    tuning_results_df.to_csv(results_dir / CV_TUNING_FILENAME, index=False)

    cv_comparison_df = _build_cv_comparison_table(
        frequency_cv=frequency_cv,
        nearest_average_cv=nearest_average_cv,
        best_rf_cv=best_rf_cv,
    )
    cv_comparison_df.to_csv(results_dir / CV_COMPARISON_FILENAME, index=False)

    # 3. Refit all 3 methods on the full development split.
    development_ids = set(
        splits_df.loc[splits_df["split"] == SPLIT_DEVELOPMENT, "player_id"]
    )
    general_test_ids = set(
        splits_df.loc[splits_df["split"] == SPLIT_GENERAL_TEST, "player_id"]
    )
    manual_test_ids = set(
        splits_df.loc[splits_df["split"] == SPLIT_MANUAL_TEST, "player_id"]
    )
    if not development_ids.isdisjoint(general_test_ids.union(manual_test_ids)):
        raise ValueError("Test player leaked into development set!")

    development_positions = position_totals[
        position_totals["player_id"].isin(development_ids)
    ].copy()
    fitted_models, supported_roles, role_feature_means, feature_importances_df = (
        _fit_final_models(development_positions, best_rf_params, feature_columns)
    )
    feature_importances_df.to_csv(results_dir / RF_IMPORTANCES_FILENAME, index=False)

    # 4. Evaluate on held-out General Test and Manual Test splits.
    general_test_summary = _evaluate_held_out_split(
        player_combined=player_combined,
        eval_player_ids=general_test_ids,
        fitted_models=fitted_models,
        supported_roles=supported_roles,
        feature_columns=feature_columns,
        top_k=top_k,
        results_dir=results_dir,
        split_prefix=SPLIT_GENERAL_TEST,
    )
    manual_test_summary = _evaluate_held_out_split(
        player_combined=player_combined,
        eval_player_ids=manual_test_ids,
        fitted_models=fitted_models,
        supported_roles=supported_roles,
        feature_columns=feature_columns,
        top_k=top_k,
        results_dir=results_dir,
        split_prefix=SPLIT_MANUAL_TEST,
    )

    locked_config = {
        "input_csv": str(input_csv),
        "best_rf_params": best_rf_params,
        "supported_roles": supported_roles,
        "feature_columns": feature_columns,
        "dev_training_rows": int(len(development_positions)),
        "dev_training_players": int(development_positions["player_id"].nunique()),
        "general_test_players": int(len(general_test_ids)),
        "manual_test_players": int(len(manual_test_ids)),
        "pipeline_config": config,
    }
    _save_model_artifacts(
        results_dir=results_dir,
        locked_config=locked_config,
        fitted_models=fitted_models,
        role_feature_means=role_feature_means,
        supported_roles=supported_roles,
    )

    _print_pipeline_summary(
        best_rf_params=best_rf_params,
        cv_comparison_df=cv_comparison_df,
        general_test_summary=general_test_summary,
        manual_test_summary=manual_test_summary,
        feature_importances_df=feature_importances_df,
        alternative_min_minutes=int(config["alternative_min_minutes"]),
    )
    return locked_config


def _make_sample_weight(df: pd.DataFrame, mode: str) -> np.ndarray | None:
    """Compute per-row training sample weights according to `mode`."""
    if mode == "none":
        return None
    if mode == "minutes":
        return df["minutes_played"].astype(float).to_numpy()
    if mode == "sqrt_minutes":
        return np.sqrt(df["minutes_played"].astype(float).to_numpy())
    raise ValueError(f"Unsupported sample_weight_mode: {mode!r}")


def _grid_entry_sort_key(entry: dict[str, Any]) -> tuple[float, int, int, int, int]:
    """Deterministic tie-breaking key favoring higher hit rate, then simpler trees."""
    cv_summary = entry["cv_summary"]
    params = entry["params"]
    depth_rank = (
        UNLIMITED_DEPTH_SORT_KEY
        if params["max_depth"] is None
        else int(params["max_depth"])
    )
    return (
        -(cv_summary["hit_rate"] or 0.0),
        depth_rank,
        -int(params["min_samples_leaf"]),
        0 if params["sample_weight_mode"] == "none" else 1,
        0 if params["class_weight"] is None else 1,
    )


def _tune_random_forest_grid(
    position_totals: pd.DataFrame,
    player_combined: pd.DataFrame,
    splits_df: pd.DataFrame,
    config: dict[str, Any],
    feature_columns: Sequence[str],
) -> tuple[dict[str, Any], pd.DataFrame, dict[str, Any]]:
    """Evaluate all configured Random Forest grid combinations via 5-fold CV."""
    seed = int(config["random_seed"])
    n_estimators = int(config["rf_n_estimators"])
    rf_grid = config["rf_grid"]

    grid_combinations = list(
        itertools.product(
            rf_grid["max_depth"],
            rf_grid["min_samples_leaf"],
            rf_grid["class_weight"],
            rf_grid["sample_weight_mode"],
        )
    )
    print(
        f"Tuning Random Forest ({n_estimators} trees) across {len(grid_combinations)} grid settings..."
    )

    grid_entries: list[dict[str, Any]] = []
    for max_depth, min_samples_leaf, class_weight, sample_weight_mode in grid_combinations:
        model_factory = functools.partial(
            RandomForestRecommender,
            n_estimators=n_estimators,
            max_depth=max_depth,
            min_samples_leaf=min_samples_leaf,
            class_weight=class_weight,
            random_state=seed,
        )
        cv_result = run_cv_for_model(
            position_totals,
            player_combined,
            splits_df,
            config,
            model_factory=model_factory,
            sample_weight_mode=sample_weight_mode,
            feature_columns=feature_columns,
        )
        params = {
            "n_estimators": n_estimators,
            "max_depth": max_depth,
            "min_samples_leaf": int(min_samples_leaf),
            "class_weight": class_weight,
            "sample_weight_mode": sample_weight_mode,
            "random_state": seed,
        }
        csv_row = {
            "max_depth": "None" if max_depth is None else str(max_depth),
            "min_samples_leaf": int(min_samples_leaf),
            "class_weight": "None" if class_weight is None else str(class_weight),
            "sample_weight_mode": sample_weight_mode,
            "hits": cv_result["hits"],
            "eligible_players": cv_result["eligible_players"],
            "hit_rate": cv_result["hit_rate"],
            "hit_rate_pct": cv_result["hit_rate_pct"],
            "main_pos_top1_acc": cv_result["main_pos_top1_acc"],
            "main_pos_topk_recall": cv_result["main_pos_topk_recall"],
        }
        grid_entries.append(
            {
                "params": params,
                "csv_row": csv_row,
                "cv_summary": cv_result,
            }
        )

    grid_entries.sort(key=_grid_entry_sort_key)
    best_entry = grid_entries[0]
    tuning_results_df = pd.DataFrame([entry["csv_row"] for entry in grid_entries])
    return best_entry["params"], tuning_results_df, best_entry["cv_summary"]


def _build_cv_comparison_table(
    frequency_cv: dict[str, Any],
    nearest_average_cv: dict[str, Any],
    best_rf_cv: dict[str, Any],
) -> pd.DataFrame:
    """Assemble the 3-method pooled CV comparison table."""
    return pd.DataFrame(
        [
            {"method": "frequency_baseline", **frequency_cv},
            {"method": "nearest_average_baseline", **nearest_average_cv},
            {"method": "random_forest", **best_rf_cv},
        ]
    )


def _fit_final_models(
    development_positions: pd.DataFrame,
    best_rf_params: dict[str, Any],
    feature_columns: Sequence[str],
) -> tuple[dict[str, BaseRecommender], list[str], pd.DataFrame, pd.DataFrame]:
    """Fit all 3 recommenders on the full development set and extract profile summaries."""
    feature_list = list(feature_columns)
    supported_roles = sorted(development_positions["position"].unique())
    development_features = development_positions[feature_list]
    development_labels = development_positions["position"]
    sample_weights = _make_sample_weight(
        development_positions, best_rf_params["sample_weight_mode"]
    )

    role_feature_means = (
        development_features.assign(position=development_labels.values)
        .groupby("position")[feature_list]
        .mean()
        .round(3)
    )

    random_forest_model = RandomForestRecommender(
        n_estimators=best_rf_params["n_estimators"],
        max_depth=best_rf_params["max_depth"],
        min_samples_leaf=best_rf_params["min_samples_leaf"],
        class_weight=best_rf_params["class_weight"],
        random_state=best_rf_params["random_state"],
    ).fit(development_features, development_labels, sample_weight=sample_weights)

    fitted_models: dict[str, BaseRecommender] = {
        "frequency_baseline": FrequencyBaseline().fit(
            development_features, development_labels
        ),
        "nearest_average_baseline": NearestAverageBaseline().fit(
            development_features, development_labels
        ),
        "random_forest": random_forest_model,
    }

    feature_importances_df = (
        pd.DataFrame(
            [
                {"feature": feature_name, "importance": importance}
                for feature_name, importance in random_forest_model.feature_importances_.items()
            ]
        )
        .sort_values("importance", ascending=False)
        .reset_index(drop=True)
    )
    return fitted_models, supported_roles, role_feature_means, feature_importances_df


def _evaluate_held_out_split(
    player_combined: pd.DataFrame,
    eval_player_ids: set[int],
    fitted_models: dict[str, BaseRecommender],
    supported_roles: list[str],
    feature_columns: Sequence[str],
    top_k: int,
    results_dir: Path,
    split_prefix: str,
) -> pd.DataFrame:
    """Rank and score all 3 fitted models on one held-out split and save its CSV outputs."""
    eval_players = (
        player_combined[player_combined["player_id"].isin(eval_player_ids)]
        .sort_values("player_id")
        .copy()
    )
    eval_features = eval_players[list(feature_columns)]
    supported_role_set = set(supported_roles)

    summaries: list[dict[str, Any]] = []
    all_rankings: list[pd.DataFrame] = []
    all_per_player: list[pd.DataFrame] = []
    all_by_role: list[pd.DataFrame] = []

    for method_name, model in fitted_models.items():
        rankings = model.rank_players(
            eval_features, eval_players["player_id"], top_k=top_k
        )
        summary, per_player, by_role = score_rankings(
            rankings,
            eval_players,
            supported_roles=supported_role_set,
            alt_column="qualifying_alternatives",
            top_k=top_k,
        )
        summaries.append({"method": method_name, **summary})
        all_rankings.append(rankings)
        all_per_player.append(per_player.assign(method=method_name))
        all_by_role.append(by_role.assign(method=method_name))

    summary_df = pd.DataFrame(summaries)
    summary_df.to_csv(results_dir / f"{split_prefix}_summary.csv", index=False)
    pd.concat(all_rankings, ignore_index=True).to_csv(
        results_dir / f"{split_prefix}_rankings.csv", index=False
    )
    pd.concat(all_per_player, ignore_index=True).to_csv(
        results_dir / f"{split_prefix}_per_player.csv", index=False
    )
    pd.concat(all_by_role, ignore_index=True).to_csv(
        results_dir / f"{split_prefix}_by_main_role.csv", index=False
    )
    return summary_df


def _save_model_artifacts(
    results_dir: Path,
    locked_config: dict[str, Any],
    fitted_models: dict[str, BaseRecommender],
    role_feature_means: pd.DataFrame,
    supported_roles: list[str],
) -> None:
    """Write `locked_config.json` and `model_bundle.pkl` to `results_dir`."""
    (results_dir / LOCKED_CONFIG_FILENAME).write_text(
        json.dumps(locked_config, indent=2) + "\n", encoding="utf-8"
    )
    bundle = {
        "models": fitted_models,
        "role_feature_means": role_feature_means,
        "supported_roles": supported_roles,
        "locked_config": locked_config,
    }
    with (results_dir / MODEL_BUNDLE_FILENAME).open("wb") as bundle_file:
        pickle.dump(bundle, bundle_file)


def _print_pipeline_summary(
    *,
    best_rf_params: dict[str, Any],
    cv_comparison_df: pd.DataFrame,
    general_test_summary: pd.DataFrame,
    manual_test_summary: pd.DataFrame,
    feature_importances_df: pd.DataFrame,
    alternative_min_minutes: int,
) -> None:
    """Print locked hyperparameters, CV comparison, held-out test tables, and top features."""
    print("\n=== LOCKED BEST RANDOM FOREST SETTINGS (5-FOLD CV) ===")
    print(json.dumps(best_rf_params, indent=2))

    print("\n=== POOLED 5-FOLD CV COMPARISON (DEVELOPMENT PLAYERS) ===")
    print(
        cv_comparison_df[
            ["method", "hits", "eligible_players", "hit_rate_pct", "main_pos_top1_acc"]
        ].to_string(index=False)
    )

    print(f"\n=== HELD-OUT GENERAL TEST RESULTS ({alternative_min_minutes}-MIN ALTS) ===")
    print(
        general_test_summary[
            [
                "method",
                "hits",
                "eligible_players",
                "hit_rate_pct",
                "only_unsupported_alt_players",
                "main_pos_top1_acc",
            ]
        ].to_string(index=False)
    )

    print("\n=== HELD-OUT MANUAL TEST RESULTS ===")
    print(
        manual_test_summary[
            ["method", "hits", "eligible_players", "hit_rate_pct", "main_pos_top1_acc"]
        ].to_string(index=False)
    )

    print("\nTop 8 Random Forest feature importances:")
    print(feature_importances_df.head(8).to_string(index=False))


def main() -> int:
    """CLI entry point for CV tuning, final training, and held-out evaluation."""
    parser = argparse.ArgumentParser(description="Tune via 5-fold CV and evaluate all 3 models.")
    parser.add_argument(
        "--input-csv",
        type=Path,
        help="Override path to the extracted player-position stats CSV",
    )
    parser.add_argument("--results-dir", type=Path, default=RESULTS_DIR)
    parser.add_argument("--config", type=Path, default=PIPELINE_CONFIG_PATH)
    args = parser.parse_args()

    config = load_config(args.config)
    input_csv = resolve_input_csv(config, args.input_csv)
    run_pipeline(input_csv, args.results_dir, config)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
