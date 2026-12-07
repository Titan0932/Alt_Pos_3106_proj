"""Top-5 alternative-position hit-rate scorer matching the project evaluation rules.

Rules:
  - Main position is allowed in the top-5 ranking under the same rule as other roles.
  - A player with >=1 qualifying alternative scores HIT (1) iff their displayed top-K
    suggestions overlap with their qualifying alternatives. Recovering the main role
    alone scores 0.
  - Players with NO qualifying alternative are tracked separately (not in denominator).
  - Players whose ONLY qualifying alternatives are unsupported stay in the eligible
    denominator and are flagged separately.

Run self-test from the repository root:
    python3 -m modeling.scorer --self-test
"""

from __future__ import annotations

import argparse
from typing import Any

import pandas as pd

PER_PLAYER_COLUMNS: tuple[str, ...] = (
    "player_id",
    "player_name",
    "main_position",
    "qualifying_alternatives",
    "has_qualifying_alt",
    "only_unsupported_alt",
    "top_k_positions",
    "matched_alternatives",
    "hit",
    "main_in_top_1",
    "main_in_top_k",
)

BY_ROLE_COLUMNS: tuple[str, ...] = (
    "main_position",
    "total_players",
    "eligible_players",
    "hits",
    "hit_rate_pct",
    "only_unsupported_alt",
)


def parse_alt_set(value: Any) -> set[str]:
    """Parse a pipe-separated alternative-positions string into a Python set."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return set()
    text = str(value).strip()
    if not text:
        return set()
    return {item.strip() for item in text.split("|") if item.strip()}


def score_rankings(
    rankings_df: pd.DataFrame,
    eval_players_df: pd.DataFrame,
    supported_roles: set[str],
    alt_column: str = "qualifying_alternatives",
    top_k: int = 5,
) -> tuple[dict[str, Any], pd.DataFrame, pd.DataFrame]:
    """Score one method's rankings against ground-truth alternative positions.

    Returns:
      - summary_dict  : overall hits, eligible_players, hit_rate, unsupported counts, diagnostics
      - per_player_df : one row per evaluated player with hit / matched_alternatives / top_k
      - by_role_df    : breakdown of hits and eligible players by `main_position`
    """
    if alt_column not in eval_players_df.columns:
        raise ValueError(
            f"Missing alternative-positions column {alt_column!r} in eval_players_df"
        )
    if "method" in rankings_df.columns and rankings_df["method"].nunique() > 1:
        raise ValueError(
            "score_rankings expects predictions for a single method; filter by 'method' first."
        )

    top_rankings_df = rankings_df[rankings_df["rank"] <= top_k].sort_values(
        ["player_id", "rank"]
    )
    if top_rankings_df.duplicated(subset=["player_id", "rank"]).any():
        raise ValueError(
            "Duplicate (player_id, rank) entries found in rankings_df."
        )
    ranked_by_player: dict[int, list[str]] = (
        top_rankings_df.groupby("player_id")["position"].apply(list).to_dict()
    )

    player_records: list[dict[str, Any]] = []
    for player in eval_players_df.itertuples(index=False):
        player_id = int(player.player_id)
        top_positions = ranked_by_player.get(player_id, [])
        if not top_positions:
            raise ValueError(f"Missing ranking predictions for player_id={player_id}")
        player_records.append(
            _score_single_player(
                player=player,
                top_positions=top_positions,
                supported_roles=supported_roles,
                alt_column=alt_column,
            )
        )

    per_player_df = pd.DataFrame(player_records, columns=PER_PLAYER_COLUMNS)
    summary = _build_overall_summary(per_player_df)
    by_role_df = _build_by_role_breakdown(per_player_df)
    return summary, per_player_df, by_role_df


def _score_single_player(
    player: Any,
    top_positions: list[str],
    supported_roles: set[str],
    alt_column: str,
) -> dict[str, Any]:
    """Compute hit, match, and diagnostic flags for a single evaluated player."""
    player_id = int(player.player_id)
    main_position = str(player.main_position)
    qualifying_alternatives = parse_alt_set(getattr(player, alt_column, ""))

    has_qualifying_alt = len(qualifying_alternatives) > 0
    supported_alternatives = qualifying_alternatives.intersection(supported_roles)
    only_unsupported_alt = has_qualifying_alt and len(supported_alternatives) == 0
    matched_alternatives = sorted(qualifying_alternatives.intersection(top_positions))
    hit = int(len(matched_alternatives) > 0) if has_qualifying_alt else None

    return {
        "player_id": player_id,
        "player_name": str(player.player_name),
        "main_position": main_position,
        "qualifying_alternatives": "|".join(sorted(qualifying_alternatives)),
        "has_qualifying_alt": int(has_qualifying_alt),
        "only_unsupported_alt": int(only_unsupported_alt),
        "top_k_positions": "|".join(top_positions),
        "matched_alternatives": "|".join(matched_alternatives),
        "hit": hit,
        "main_in_top_1": int(top_positions[0] == main_position),
        "main_in_top_k": int(main_position in top_positions),
    }


def _build_overall_summary(per_player_df: pd.DataFrame) -> dict[str, Any]:
    """Aggregate per-player scoring rows into an overall evaluation summary dict."""
    if per_player_df.empty:
        return {
            "total_eval_players": 0,
            "eligible_players": 0,
            "hits": 0,
            "hit_rate": None,
            "hit_rate_pct": None,
            "only_unsupported_alt_players": 0,
            "no_qualifying_alt_players": 0,
            "main_pos_top1_acc": None,
            "main_pos_topk_recall": None,
        }

    eligible_players_df = per_player_df[per_player_df["has_qualifying_alt"] == 1]
    eligible_count = int(len(eligible_players_df))
    hit_count = int(eligible_players_df["hit"].sum()) if eligible_count > 0 else 0
    hit_rate = (hit_count / eligible_count) if eligible_count > 0 else None
    unsupported_only_count = (
        int(eligible_players_df["only_unsupported_alt"].sum())
        if eligible_count > 0
        else 0
    )
    no_alt_count = int((per_player_df["has_qualifying_alt"] == 0).sum())

    return {
        "total_eval_players": int(len(per_player_df)),
        "eligible_players": eligible_count,
        "hits": hit_count,
        "hit_rate": round(hit_rate, 4) if hit_rate is not None else None,
        "hit_rate_pct": round(100.0 * hit_rate, 2) if hit_rate is not None else None,
        "only_unsupported_alt_players": unsupported_only_count,
        "no_qualifying_alt_players": no_alt_count,
        "main_pos_top1_acc": round(float(per_player_df["main_in_top_1"].mean()), 4),
        "main_pos_topk_recall": round(float(per_player_df["main_in_top_k"].mean()), 4),
    }


def _build_by_role_breakdown(per_player_df: pd.DataFrame) -> pd.DataFrame:
    """Summarize hits and eligible player counts grouped by `main_position`."""
    if per_player_df.empty:
        return pd.DataFrame(columns=BY_ROLE_COLUMNS)

    role_records: list[dict[str, Any]] = []
    for main_position, role_rows in per_player_df.groupby("main_position"):
        eligible_role_rows = role_rows[role_rows["has_qualifying_alt"] == 1]
        eligible_count = int(len(eligible_role_rows))
        hit_count = int(eligible_role_rows["hit"].sum()) if eligible_count > 0 else 0
        role_records.append(
            {
                "main_position": main_position,
                "total_players": int(len(role_rows)),
                "eligible_players": eligible_count,
                "hits": hit_count,
                "hit_rate_pct": round(100.0 * hit_count / eligible_count, 2)
                if eligible_count > 0
                else None,
                "only_unsupported_alt": int(
                    eligible_role_rows["only_unsupported_alt"].sum()
                )
                if eligible_count > 0
                else 0,
            }
        )
    return (
        pd.DataFrame(role_records, columns=BY_ROLE_COLUMNS)
        .sort_values(["eligible_players", "main_position"], ascending=[False, True])
        .reset_index(drop=True)
    )


def run_self_test() -> None:
    """Verify the hand-worked examples from 02-teammate-a-data-and-evaluation.md."""
    supported = {"Right Back", "Right Midfield", "Left Back", "Right Wing", "Center Forward"}
    eval_df = pd.DataFrame(
        [
            # Player 1: main=RB, alt=RM -> list has both -> HIT (1)
            {"player_id": 1, "player_name": "Hit Player", "main_position": "Right Back", "qualifying_alternatives": "Right Midfield"},
            # Player 2: main=RB, alt=RM -> list has RB only -> MISS (0)
            {"player_id": 2, "player_name": "Miss Player", "main_position": "Right Back", "qualifying_alternatives": "Right Midfield"},
            # Player 3: main=CF, no alt -> excluded from eligible denominator
            {"player_id": 3, "player_name": "No Alt Player", "main_position": "Center Forward", "qualifying_alternatives": ""},
            # Player 4: main=RB, alt=Center Back (unsupported) -> in eligible denominator, MISS (0), flagged
            {"player_id": 4, "player_name": "Unsupported Alt", "main_position": "Right Back", "qualifying_alternatives": "Center Back"},
        ]
    )

    def make_ranks(player_id: int, positions: list[str]) -> list[dict[str, Any]]:
        return [
            {
                "player_id": player_id,
                "method": "test",
                "rank": rank,
                "position": position,
                "score": 1.0 - (rank - 1) * 0.1,
            }
            for rank, position in enumerate(positions, start=1)
        ]

    rankings_df = pd.DataFrame(
        make_ranks(1, ["Right Back", "Right Midfield", "Left Back", "Right Wing", "Center Forward"])
        + make_ranks(2, ["Right Back", "Left Back", "Right Wing", "Center Forward"])
        + make_ranks(3, ["Center Forward", "Right Wing", "Right Midfield", "Right Back", "Left Back"])
        + make_ranks(4, ["Right Back", "Left Back", "Right Midfield", "Right Wing", "Center Forward"])
    )

    summary, per_player, _ = score_rankings(rankings_df, eval_df, supported_roles=supported, top_k=5)
    assert summary["eligible_players"] == 3, f"Expected 3 eligible players, got {summary}"
    assert summary["hits"] == 1, f"Expected 1 hit, got {summary}"
    assert summary["only_unsupported_alt_players"] == 1
    assert summary["no_qualifying_alt_players"] == 1
    assert per_player.loc[per_player["player_id"] == 1, "hit"].iloc[0] == 1
    assert per_player.loc[per_player["player_id"] == 2, "hit"].iloc[0] == 0
    assert pd.isna(per_player.loc[per_player["player_id"] == 3, "hit"].iloc[0])
    assert per_player.loc[per_player["player_id"] == 4, "only_unsupported_alt"].iloc[0] == 1
    print("[PASS] scorer.py self-test passed (hit, main-only miss, no-alt, and unsupported-alt OK).")


def main() -> int:
    """CLI entry point for running scorer self-tests."""
    parser = argparse.ArgumentParser(description="Top-5 alternative-position scorer & self-test.")
    parser.add_argument("--self-test", action="store_true", help="Run hand-worked scorer tests.")
    args = parser.parse_args()
    if args.self_test:
        run_self_test()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
