"""Runnable CLI player walkthrough & recommendation demo.

Loads `results/model_bundle.pkl` and the CSV data via `modeling.data_loader`,
then displays a player's main position, verified alternatives, top-5 rankings from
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
    FEATURE_DISPLAY_META,
    MODEL_FEATURE_COLUMNS,
    PIPELINE_CONFIG_PATH,
    RESULTS_DIR,
    load_config,
    resolve_input_csv,
)
from modeling.data_loader import load_tables
from modeling.features import compute_features
from modeling.scorer import parse_alt_set


def _pick_comparison_features(
    player_feats: pd.Series,
    role_means: pd.DataFrame,
    target_role: str,
    n_features: int = 3,
) -> list[str]:
    overall_mean = role_means.mean(axis=0)
    overall_std = role_means.std(axis=0).replace(0, np.nan)
    role_vec = role_means.loc[target_role]

    scored: list[tuple[float, str]] = []
    for col in MODEL_FEATURE_COLUMNS:
        std_val = overall_std[col]
        if pd.isna(std_val) or std_val == 0 or pd.isna(player_feats[col]):
            continue
        role_distinctiveness = abs((role_vec[col] - overall_mean[col]) / std_val)
        player_gap = abs((player_feats[col] - role_vec[col]) / std_val)
        scored.append((float(role_distinctiveness - 0.6 * player_gap), col))

    scored.sort(key=lambda item: (-item[0], item[1]))
    return [col for _, col in scored[:n_features]]


def format_player_walkthrough(
    player_row: pd.Series,
    bundle: dict[str, Any],
    split_row: pd.Series | None = None,
    top_k: int = 5,
) -> str:
    models = bundle["models"]
    role_means: pd.DataFrame = bundle["role_feature_means"]

    single_df = pd.DataFrame([player_row])
    X_player = compute_features(single_df)
    player_feats = X_player.iloc[0]

    pid = int(player_row["player_id"])
    name = str(player_row["player_name"])
    teams = str(player_row.get("teams", ""))
    main_pos = str(player_row["main_position"])
    main_min = float(player_row.get("main_position_minutes", 0.0))
    total_min = float(player_row["minutes_played"])
    alts = sorted(parse_alt_set(player_row.get("qualifying_alternatives", "")))
    split_label = str(split_row["split"]) if split_row is not None else "unknown"

    lines: list[str] = []
    lines.append("=" * 76)
    lines.append(f"PLAYER POSITION RECOMMENDATION WALKTHROUGH: {name} (ID: {pid})")
    lines.append("=" * 76)
    lines.append(f"Team(s)                : {teams}")
    lines.append(f"Split                  : {split_label}")
    lines.append(f"Total outfield minutes : {total_min:.1f} min")
    lines.append(f"Main position          : {main_pos} ({main_min:.1f} min)")
    lines.append(
        f"Verified alternatives  : {', '.join(alts) if alts else 'None (>=180 min)'}"
    )
    lines.append("")

    method_titles = [
        ("frequency_baseline", "1. Frequency Baseline (training profile count; higher = more common)"),
        ("nearest_average_baseline", "2. Nearest-Average Baseline (Euclidean distance; smaller = closer)"),
        ("random_forest", "3. Random Forest (predicted probability; higher = stronger match)"),
    ]

    rf_ranks_df: pd.DataFrame | None = None
    for method_key, header in method_titles:
        model = models[method_key]
        ranks = model.rank_players(X_player, [pid], top_k=top_k)
        if method_key == "random_forest":
            rf_ranks_df = ranks

        lines.append(header)
        for row in ranks.itertuples(index=False):
            tags: list[str] = []
            if row.position == main_pos:
                tags.append("MAIN")
            if row.position in alts:
                tags.append("VERIFIED ALT - HIT")
            tag_str = f"  <-- [{' | '.join(tags)}]" if tags else ""
            lines.append(f"   #{row.rank}  {row.position:28s}  score={row.score:7.4f}{tag_str}")
        lines.append("")

    if rf_ranks_df is not None:
        lines.append("-" * 76)
        lines.append("PROFILE COMPARISONS FOR RANDOM FOREST TOP-5 (player vs. role training avg)")
        lines.append("Note: These show statistical resemblance, not causal proof of future fit.")
        lines.append("-" * 76)
        for row in rf_ranks_df.itertuples(index=False):
            role = str(row.position)
            comp_cols = _pick_comparison_features(player_feats, role_means, role, n_features=3)
            lines.append(f"#{row.rank} {role} (RF prob = {row.score:.3f}):")
            for col in comp_cols:
                label, unit = FEATURE_DISPLAY_META[col]
                p_val = player_feats[col]
                r_val = role_means.loc[role, col]
                lines.append(
                    f"   - {label:22s}: player {p_val:6.2f}{unit}  vs.  {role} avg {r_val:6.2f}{unit}"
                )
        lines.append("")

    return "\n".join(lines)


def find_player_row(
    comb_df: pd.DataFrame, player_id: int | None, player_name: str | None
) -> pd.Series:
    if player_id is not None:
        matches = comb_df[comb_df["player_id"] == player_id]
        if matches.empty:
            raise ValueError(f"No eligible player found with player_id={player_id}")
        return matches.iloc[0]

    if player_name:
        mask = comb_df["player_name"].str.casefold().str.contains(player_name.casefold(), na=False)
        matches = comb_df[mask]
        if matches.empty:
            raise ValueError(f"No eligible player matching {player_name!r}")
        if len(matches) > 1:
            exact = matches[matches["player_name"].str.casefold() == player_name.casefold()]
            if len(exact) == 1:
                return exact.iloc[0]
            choices = ", ".join(
                f"{r.player_name} (ID {r.player_id})" for r in matches.head(8).itertuples(index=False)
            )
            raise ValueError(f"Multiple players matched {player_name!r}: {choices}. Use --player-id.")
        return matches.iloc[0]

    raise ValueError("Provide either --player-id or --player-name.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Interactive player position-recommendation walkthrough.")
    parser.add_argument("--player-id", type=int, help="StatsBomb player_id")
    parser.add_argument("--player-name", type=str, help="Player name (or unique substring)")
    parser.add_argument("--input-csv", type=Path, help="Override teammate CSV path")
    parser.add_argument("--config", type=Path, default=PIPELINE_CONFIG_PATH)
    parser.add_argument("--results-dir", type=Path, default=RESULTS_DIR)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--save", type=Path, help="Optional file path to save the walkthrough text")
    args = parser.parse_args()

    config = load_config(args.config)
    input_csv = resolve_input_csv(config, args.input_csv)
    _, comb_df = load_tables(input_csv, config)

    splits_path = args.results_dir / "player_splits.csv"
    splits_df = pd.read_csv(splits_path) if splits_path.exists() else None

    with (args.results_dir / "model_bundle.pkl").open("rb") as file:
        bundle = pickle.load(file)

    player_row = find_player_row(comb_df, args.player_id, args.player_name)
    split_row = None
    if splits_df is not None:
        sub = splits_df[splits_df["player_id"] == int(player_row["player_id"])]
        if not sub.empty:
            split_row = sub.iloc[0]

    text = format_player_walkthrough(player_row, bundle, split_row=split_row, top_k=args.top_k)
    print(text)

    if args.save:
        args.save.parent.mkdir(parents=True, exist_ok=True)
        args.save.write_text(text + "\n", encoding="utf-8")
        print(f"Saved walkthrough backup to {args.save}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
