"""Shared feature engineering and train-only preprocessing for all models.

Both training profiles (`position_totals`) and recommendation profiles
(`player_combined`) pass through `compute_features()` so every per-90 rate is
computed identically with zero metadata leakage.

Run self-test from the repository root:
    python3 -m modeling.features --self-test
"""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler

from modeling.config import (
    MODEL_FEATURE_COLUMNS,
    PER_90_SOURCE_COLUMNS,
    RAW_EVENT_TOTAL_COLUMNS,
)


def compute_features(df: pd.DataFrame) -> pd.DataFrame:
    """Convert raw `event_total_*` counts + `minutes_played` into per-90 model features.

    Strictly returns ONLY `MODEL_FEATURE_COLUMNS` in a fixed order, ensuring
    metadata (`player_id`, `player_name`, `position`, `minutes_played`, `split`)
    never leaks into model inputs.
    """
    required = {"minutes_played"} | set(RAW_EVENT_TOTAL_COLUMNS)
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Missing required columns for feature calculation: {sorted(missing)}")

    minutes = df["minutes_played"].astype(float).to_numpy()
    if np.any(minutes <= 0):
        raise ValueError("minutes_played must be strictly positive for all rows")

    rate = 90.0 / minutes
    out: dict[str, np.ndarray] = {}
    for src_col, dest_col in PER_90_SOURCE_COLUMNS:
        out[dest_col] = df[src_col].astype(float).to_numpy() * rate

    return pd.DataFrame(out, index=df.index)[MODEL_FEATURE_COLUMNS]


class FeaturePreprocessor:
    """Median imputer (+ optional StandardScaler) fit strictly on training rows."""

    def __init__(self, scale: bool = True) -> None:
        self.scale = scale
        self.imputer = SimpleImputer(strategy="median")
        self.scaler = StandardScaler() if scale else None
        self.is_fitted = False

    def fit(self, X_train: pd.DataFrame) -> FeaturePreprocessor:
        X_imp = self.imputer.fit_transform(X_train[MODEL_FEATURE_COLUMNS])
        if self.scaler is not None:
            self.scaler.fit(X_imp)
        self.is_fitted = True
        return self

    def transform(self, X: pd.DataFrame) -> np.ndarray:
        if not self.is_fitted:
            raise RuntimeError("FeaturePreprocessor must be fit on training data first")
        X_imp = self.imputer.transform(X[MODEL_FEATURE_COLUMNS])
        if self.scaler is not None:
            return self.scaler.transform(X_imp)
        return X_imp

    def fit_transform(self, X_train: pd.DataFrame) -> np.ndarray:
        return self.fit(X_train).transform(X_train)


def run_self_test() -> None:
    """Verify hand-worked per-90 rate math and zero metadata leakage."""
    base = {col: 0.0 for col in RAW_EVENT_TOTAL_COLUMNS}
    row1 = {**base, "minutes_played": 60.0, "event_total_duel": 3.0, "event_total_pass": 30.0}
    row2 = {**base, "minutes_played": 90.0, "event_total_duel": 2.0, "event_total_pass": 50.0}

    df = pd.DataFrame([row1, row2])
    df["player_id"] = [1, 2]
    df["position"] = ["Right Back", "Left Back"]

    feats = compute_features(df)
    assert list(feats.columns) == MODEL_FEATURE_COLUMNS
    assert "player_id" not in feats.columns and "minutes_played" not in feats.columns
    assert np.isclose(feats.loc[0, "duel_per_90"], 4.5), "3 duels / 60 min should be 4.5/90"
    assert np.isclose(feats.loc[0, "pass_per_90"], 45.0), "30 passes / 60 min should be 45/90"

    prep = FeaturePreprocessor(scale=True).fit(feats)
    transformed = prep.transform(feats)
    assert not np.isnan(transformed).any()
    print("[PASS] features.py self-test passed.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Feature calculation module & self-test.")
    parser.add_argument("--self-test", action="store_true", help="Run unit tests.")
    args = parser.parse_args()
    if args.self_test:
        run_self_test()
    else:
        print(f"Configured {len(MODEL_FEATURE_COLUMNS)} model features:")
        for col in MODEL_FEATURE_COLUMNS:
            print(f"  - {col}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
