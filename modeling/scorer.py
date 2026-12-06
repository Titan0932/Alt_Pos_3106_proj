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
    top_df = rankings_df[rankings_df["rank"] <= top_k].sort_values(["player_id", "rank"])
    ranked_by_player: dict[int, list[str]] = (
        top_df.groupby("player_id")["position"].apply(list).to_dict()
    )

    rows: list[dict[str, Any]] = []
    for p in eval_players_df.itertuples(index=False):
        pid = int(p.player_id)
        main_pos = str(p.main_position)
        alts = parse_alt_set(getattr(p, alt_column, ""))
        top_positions = ranked_by_player.get(pid, [])
        if not top_positions:
            raise ValueError(f"Missing ranking predictions for player_id={pid}")

        has_alt = len(alts) > 0
        supported_alts = alts & supported_roles
        only_unsupported = has_alt and len(supported_alts) == 0
        matched = sorted(set(top_positions) & alts)
        hit = int(len(matched) > 0) if has_alt else None

        rows.append(
            {
                "player_id": pid,
                "player_name": str(p.player_name),
                "main_position": main_pos,
                "qualifying_alternatives": "|".join(sorted(alts)),
                "has_qualifying_alt": int(has_alt),
                "only_unsupported_alt": int(only_unsupported),
                "top_k_positions": "|".join(top_positions),
                "matched_alternatives": "|".join(matched),
                "hit": hit,
                "main_in_top_1": int(top_positions[0] == main_pos),
                "main_in_top_k": int(main_pos in top_positions),
            }
        )

    per_player_df = pd.DataFrame(rows)
    elig_df = per_player_df[per_player_df["has_qualifying_alt"] == 1]

    eligible_count = int(len(elig_df))
    hits = int(elig_df["hit"].sum()) if eligible_count > 0 else 0
    hit_rate = (hits / eligible_count) if eligible_count > 0 else None
    unsupported_only_count = int(elig_df["only_unsupported_alt"].sum()) if eligible_count > 0 else 0
    no_alt_count = int((per_player_df["has_qualifying_alt"] == 0).sum())

    summary = {
        "total_eval_players": int(len(per_player_df)),
        "eligible_players": eligible_count,
        "hits": hits,
        "hit_rate": round(hit_rate, 4) if hit_rate is not None else None,
        "hit_rate_pct": round(100.0 * hit_rate, 2) if hit_rate is not None else None,
        "only_unsupported_alt_players": unsupported_only_count,
        "no_qualifying_alt_players": no_alt_count,
        "main_pos_top1_acc": round(float(per_player_df["main_in_top_1"].mean()), 4)
        if len(per_player_df) > 0
        else None,
        "main_pos_topk_recall": round(float(per_player_df["main_in_top_k"].mean()), 4)
        if len(per_player_df) > 0
        else None,
    }

    role_records: list[dict[str, Any]] = []
    for role, grp in per_player_df.groupby("main_position"):
        role_elig = grp[grp["has_qualifying_alt"] == 1]
        n_elig = int(len(role_elig))
        n_hits = int(role_elig["hit"].sum()) if n_elig > 0 else 0
        role_records.append(
            {
                "main_position": role,
                "total_players": int(len(grp)),
                "eligible_players": n_elig,
                "hits": n_hits,
                "hit_rate_pct": round(100.0 * n_hits / n_elig, 2) if n_elig > 0 else None,
                "only_unsupported_alt": int(role_elig["only_unsupported_alt"].sum()) if n_elig > 0 else 0,
            }
        )
    by_role_df = (
        pd.DataFrame(role_records)
        .sort_values(["eligible_players", "main_position"], ascending=[False, True])
        .reset_index(drop=True)
    )
    return summary, per_player_df, by_role_df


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

    def make_ranks(pid: int, positions: list[str]) -> list[dict[str, Any]]:
        return [
            {"player_id": pid, "method": "test", "rank": i + 1, "position": pos, "score": 1.0 - i * 0.1}
            for i, pos in enumerate(positions)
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
    parser = argparse.ArgumentParser(description="Top-5 alternative-position scorer & self-test.")
    parser.add_argument("--self-test", action="store_true", help="Run hand-worked scorer tests.")
    args = parser.parse_args()
    if args.self_test:
        run_self_test()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
