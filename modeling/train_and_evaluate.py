"""Train, tune via 5-fold player-grouped CV, and evaluate all 3 position recommenders.

Reads directly from the teammate's CSV (`premier_league_2015_16_player_position_stats.csv`)
via `modeling.data_loader` and uses the player-grouped splits in `results/player_splits.csv`.

Run from the repository root:
    python3 -m modeling.train_and_evaluate
"""

from __future__ import annotations

import argparse
import itertools
import json
import pickle
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from modeling.config import (
    MODEL_FEATURE_COLUMNS,
    PIPELINE_CONFIG_PATH,
    RESULTS_DIR,
    load_config,
    resolve_input_csv,
)
from modeling.data_loader import load_tables
from modeling.features import compute_features
from modeling.models import (
    BaseRecommender,
    FrequencyBaseline,
    NearestAverageBaseline,
    RandomForestRecommender,
)
from modeling.scorer import score_rankings


def _make_sample_weight(df: pd.DataFrame, mode: str) -> np.ndarray | None:
    if mode == "none":
        return None
    if mode == "minutes":
        return df["minutes_played"].astype(float).to_numpy()
    if mode == "sqrt_minutes":
        return np.sqrt(df["minutes_played"].astype(float).to_numpy())
    raise ValueError(f"Unsupported sample_weight_mode: {mode!r}")


def _depth_sort_key(depth: int | None) -> int:
    return 10_000 if depth is None else int(depth)


def run_cv_for_model(
    pos_df: pd.DataFrame,
    comb_df: pd.DataFrame,
    splits_df: pd.DataFrame,
    config: dict[str, Any],
    model_factory,
    sample_weight_mode: str = "none",
) -> dict[str, Any]:
    n_folds = int(config["cv_folds"])
    top_k = int(config["top_k"])

    dev_splits = splits_df[splits_df["split"] == "development"]
    fold_rankings: list[pd.DataFrame] = []
    fold_eval_dfs: list[pd.DataFrame] = []
    fold_supported_sets: list[set[str]] = []

    for fold in range(n_folds):
        train_pids = set(dev_splits.loc[dev_splits["fold"] != fold, "player_id"])
        val_pids = set(dev_splits.loc[dev_splits["fold"] == fold, "player_id"])
        assert train_pids.isdisjoint(val_pids), f"Player leakage detected in fold {fold}!"

        train_pos = pos_df[pos_df["player_id"].isin(train_pids)].copy()
        val_comb = comb_df[comb_df["player_id"].isin(val_pids)].copy()

        X_train = compute_features(train_pos)
        y_train = train_pos["position"]
        X_val = compute_features(val_comb)
        sw = _make_sample_weight(train_pos, sample_weight_mode)

        model: BaseRecommender = model_factory()
        model.fit(X_train, y_train, sample_weight=sw)
        ranks = model.rank_players(X_val, val_comb["player_id"], top_k=top_k)

        fold_rankings.append(ranks)
        fold_eval_dfs.append(val_comb)
        fold_supported_sets.append(set(y_train.unique()))

    pooled_rankings = pd.concat(fold_rankings, ignore_index=True)
    pooled_eval = pd.concat(fold_eval_dfs, ignore_index=True)
    common_supported = set.intersection(*fold_supported_sets)

    summary, _, _ = score_rankings(
        pooled_rankings,
        pooled_eval,
        supported_roles=common_supported,
        alt_column="qualifying_alternatives",
        top_k=top_k,
    )
    return summary


def run_pipeline(
    input_csv: Path,
    results_dir: Path,
    config: dict[str, Any],
) -> dict[str, Any]:
    results_dir.mkdir(parents=True, exist_ok=True)

    pos_df, comb_df = load_tables(input_csv, config)
    splits_path = results_dir / "player_splits.csv"
    if not splits_path.exists():
        raise FileNotFoundError(
            f"Missing {splits_path}. Run `python3 -m modeling.splits` first."
        )
    splits_df = pd.read_csv(splits_path)

    seed = int(config["random_seed"])
    n_estimators = int(config["rf_n_estimators"])
    top_k = int(config["top_k"])

    print(
        f"Loaded {len(pos_df)} training rows ({pos_df['position'].nunique()} roles) and "
        f"{len(comb_df)} players from {input_csv.name}"
    )

    # 1. Baselines on 5-fold CV
    print("Running 5-fold player-grouped CV on development players...")
    freq_cv = run_cv_for_model(pos_df, comb_df, splits_df, config, FrequencyBaseline)
    near_cv = run_cv_for_model(pos_df, comb_df, splits_df, config, NearestAverageBaseline)

    # 2. Tune Random Forest Grid on 5-fold CV
    rf_grid = config["rf_grid"]
    grid_rows: list[dict[str, Any]] = []
    combos = list(
        itertools.product(
            rf_grid["max_depth"],
            rf_grid["min_samples_leaf"],
            rf_grid["class_weight"],
            rf_grid["sample_weight_mode"],
        )
    )
    print(f"Tuning Random Forest ({n_estimators} trees) across {len(combos)} grid settings...")

    for max_depth, min_leaf, class_weight, sw_mode in combos:
        cv_res = run_cv_for_model(
            pos_df,
            comb_df,
            splits_df,
            config,
            model_factory=lambda md=max_depth, ml=min_leaf, cw=class_weight: RandomForestRecommender(
                n_estimators=n_estimators,
                max_depth=md,
                min_samples_leaf=ml,
                class_weight=cw,
                random_state=seed,
            ),
            sample_weight_mode=sw_mode,
        )
        grid_rows.append(
            {
                "max_depth": "None" if max_depth is None else str(max_depth),
                "_raw_max_depth": max_depth,
                "min_samples_leaf": int(min_leaf),
                "class_weight": "None" if class_weight is None else str(class_weight),
                "_raw_class_weight": class_weight,
                "sample_weight_mode": sw_mode,
                "hits": cv_res["hits"],
                "eligible_players": cv_res["eligible_players"],
                "hit_rate": cv_res["hit_rate"],
                "hit_rate_pct": cv_res["hit_rate_pct"],
                "main_pos_top1_acc": cv_res["main_pos_top1_acc"],
                "main_pos_topk_recall": cv_res["main_pos_topk_recall"],
            }
        )

    grid_rows.sort(
        key=lambda r: (
            -(r["hit_rate"] or 0.0),
            _depth_sort_key(r["_raw_max_depth"]),
            -r["min_samples_leaf"],
            0 if r["sample_weight_mode"] == "none" else 1,
            0 if r["_raw_class_weight"] is None else 1,
        )
    )
    best = grid_rows[0]
    best_rf_params = {
        "n_estimators": n_estimators,
        "max_depth": best["_raw_max_depth"],
        "min_samples_leaf": best["min_samples_leaf"],
        "class_weight": best["_raw_class_weight"],
        "sample_weight_mode": best["sample_weight_mode"],
        "random_state": seed,
    }

    pd.DataFrame(
        [{k: v for k, v in row.items() if not k.startswith("_")} for row in grid_rows]
    ).to_csv(results_dir / "cv_tuning_results.csv", index=False)

    cv_comp_df = pd.DataFrame(
        [
            {"method": "frequency_baseline", **freq_cv},
            {"method": "nearest_average_baseline", **near_cv},
            {
                "method": "random_forest",
                "total_eval_players": freq_cv["total_eval_players"],
                "eligible_players": best["eligible_players"],
                "hits": best["hits"],
                "hit_rate": best["hit_rate"],
                "hit_rate_pct": best["hit_rate_pct"],
                "only_unsupported_alt_players": freq_cv["only_unsupported_alt_players"],
                "no_qualifying_alt_players": freq_cv["no_qualifying_alt_players"],
                "main_pos_top1_acc": best["main_pos_top1_acc"],
                "main_pos_topk_recall": best["main_pos_topk_recall"],
            },
        ]
    )
    cv_comp_df.to_csv(results_dir / "cv_method_comparison.csv", index=False)

    # 3. Refit all 3 methods on FULL development set
    dev_pids = set(splits_df.loc[splits_df["split"] == "development", "player_id"])
    gen_test_pids = set(splits_df.loc[splits_df["split"] == "general_test", "player_id"])
    man_test_pids = set(splits_df.loc[splits_df["split"] == "manual_test", "player_id"])
    assert dev_pids.isdisjoint(gen_test_pids | man_test_pids), "Test player leaked into dev set!"

    dev_train_pos = pos_df[pos_df["player_id"].isin(dev_pids)].copy()
    supported_roles = sorted(dev_train_pos["position"].unique())

    X_dev = compute_features(dev_train_pos)
    y_dev = dev_train_pos["position"]
    sw_dev = _make_sample_weight(dev_train_pos, best_rf_params["sample_weight_mode"])

    role_feature_means = (
        X_dev.assign(position=y_dev.values)
        .groupby("position")[MODEL_FEATURE_COLUMNS]
        .mean()
        .round(3)
    )

    fitted_models: dict[str, BaseRecommender] = {
        "frequency_baseline": FrequencyBaseline().fit(X_dev, y_dev),
        "nearest_average_baseline": NearestAverageBaseline().fit(X_dev, y_dev),
        "random_forest": RandomForestRecommender(
            n_estimators=best_rf_params["n_estimators"],
            max_depth=best_rf_params["max_depth"],
            min_samples_leaf=best_rf_params["min_samples_leaf"],
            class_weight=best_rf_params["class_weight"],
            random_state=best_rf_params["random_state"],
        ).fit(X_dev, y_dev, sample_weight=sw_dev),
    }

    rf_model: RandomForestRecommender = fitted_models["random_forest"]  # type: ignore[assignment]
    imp_df = (
        pd.DataFrame(
            [
                {"feature": feat, "importance": imp}
                for feat, imp in rf_model.feature_importances_.items()
            ]
        )
        .sort_values("importance", ascending=False)
        .reset_index(drop=True)
    )
    imp_df.to_csv(results_dir / "rf_feature_importances.csv", index=False)

    # 4. Evaluate on General Test and Manual Test
    def evaluate_split(eval_pids: set[int], prefix: str) -> pd.DataFrame:
        eval_comb = comb_df[comb_df["player_id"].isin(eval_pids)].sort_values("player_id").copy()
        X_eval = compute_features(eval_comb)

        summaries: list[dict[str, Any]] = []
        all_rankings: list[pd.DataFrame] = []
        all_per_player: list[pd.DataFrame] = []
        all_by_role: list[pd.DataFrame] = []

        for method_name, model in fitted_models.items():
            ranks = model.rank_players(X_eval, eval_comb["player_id"], top_k=top_k)
            summary, per_player, by_role = score_rankings(
                ranks,
                eval_comb,
                supported_roles=set(supported_roles),
                alt_column="qualifying_alternatives",
                top_k=top_k,
            )
            summaries.append({"method": method_name, **summary})
            all_rankings.append(ranks)
            all_per_player.append(per_player.assign(method=method_name))
            all_by_role.append(by_role.assign(method=method_name))

        summary_df = pd.DataFrame(summaries)
        summary_df.to_csv(results_dir / f"{prefix}_summary.csv", index=False)
        pd.concat(all_rankings, ignore_index=True).to_csv(
            results_dir / f"{prefix}_rankings.csv", index=False
        )
        pd.concat(all_per_player, ignore_index=True).to_csv(
            results_dir / f"{prefix}_per_player.csv", index=False
        )
        pd.concat(all_by_role, ignore_index=True).to_csv(
            results_dir / f"{prefix}_by_main_role.csv", index=False
        )
        return summary_df

    gen_summary = evaluate_split(gen_test_pids, "general_test")
    man_summary = evaluate_split(man_test_pids, "manual_test")

    locked_config = {
        "input_csv": str(input_csv),
        "best_rf_params": best_rf_params,
        "supported_roles": supported_roles,
        "feature_columns": MODEL_FEATURE_COLUMNS,
        "dev_training_rows": int(len(dev_train_pos)),
        "dev_training_players": int(dev_train_pos["player_id"].nunique()),
        "general_test_players": int(len(gen_test_pids)),
        "manual_test_players": int(len(man_test_pids)),
        "pipeline_config": config,
    }
    (results_dir / "locked_config.json").write_text(
        json.dumps(locked_config, indent=2) + "\n", encoding="utf-8"
    )

    bundle = {
        "models": fitted_models,
        "role_feature_means": role_feature_means,
        "supported_roles": supported_roles,
        "locked_config": locked_config,
    }
    with (results_dir / "model_bundle.pkl").open("wb") as file:
        pickle.dump(bundle, file)

    print("\n=== LOCKED BEST RANDOM FOREST SETTINGS (5-FOLD CV) ===")
    print(json.dumps(best_rf_params, indent=2))

    print("\n=== POOLED 5-FOLD CV COMPARISON (DEVELOPMENT PLAYERS) ===")
    print(cv_comp_df[["method", "hits", "eligible_players", "hit_rate_pct", "main_pos_top1_acc"]].to_string(index=False))

    print("\n=== HELD-OUT GENERAL TEST RESULTS (180-MIN ALTS) ===")
    print(gen_summary[["method", "hits", "eligible_players", "hit_rate_pct", "only_unsupported_alt_players", "main_pos_top1_acc"]].to_string(index=False))

    print("\n=== HELD-OUT MANUAL TEST RESULTS ===")
    print(man_summary[["method", "hits", "eligible_players", "hit_rate_pct", "main_pos_top1_acc"]].to_string(index=False))

    print("\nTop 8 Random Forest feature importances:")
    print(imp_df.head(8).to_string(index=False))

    return locked_config


def main() -> int:
    parser = argparse.ArgumentParser(description="Tune via 5-fold CV and evaluate all 3 models.")
    parser.add_argument("--input-csv", type=Path, help="Override teammate CSV path")
    parser.add_argument("--results-dir", type=Path, default=RESULTS_DIR)
    parser.add_argument("--config", type=Path, default=PIPELINE_CONFIG_PATH)
    args = parser.parse_args()

    config = load_config(args.config)
    input_csv = resolve_input_csv(config, args.input_csv)
    run_pipeline(input_csv, args.results_dir, config)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
