"""Train-only feature preprocessing for all position-recommendation models.

Per-90 model features (`MODEL_FEATURE_COLUMNS`) are populated directly by
`modeling.data_loader.load_tables()`. `FeaturePreprocessor` strictly selects
`MODEL_FEATURE_COLUMNS`, imputes missing values with training medians, and
optionally standardizes features so metadata never leaks into models.

Run self-test from the repository root:
    python3 -m modeling.features --self-test
"""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler

from modeling.config import MODEL_FEATURE_COLUMNS, RAW_EVENT_TOTAL_COLUMNS
from modeling.data_loader import _add_per_90_columns


class FeaturePreprocessor:
    """Fills missing values with training medians and optionally standardizes features."""

    def __init__(self, scale: bool = True) -> None:
        self.scale = scale
        self.imputer = SimpleImputer(strategy="median")
        self.scaler = StandardScaler() if scale else None
        self.is_fitted = False

    def fit_transform(self, X_train: pd.DataFrame) -> np.ndarray:
        """Learn medians (and scaling stats) from training rows and transform them."""
        features = self.imputer.fit_transform(X_train[MODEL_FEATURE_COLUMNS])
        if self.scaler is not None:
            features = self.scaler.fit_transform(features)
        self.is_fitted = True
        return features

    def transform(self, X: pd.DataFrame) -> np.ndarray:
        """Apply the already-learned medians (and scaling) to new rows."""
        if not self.is_fitted:
            raise RuntimeError("FeaturePreprocessor must be fit on training data first")

        features = self.imputer.transform(X[MODEL_FEATURE_COLUMNS])
        if self.scaler is not None:
            features = self.scaler.transform(features)
        return features

    def fit(self, X_train: pd.DataFrame) -> FeaturePreprocessor:
        """Learn preprocessing stats from training rows."""
        self.fit_transform(X_train)
        return self


def run_self_test() -> None:
    """Verify per-90 rate calculation, median imputation, scaling, and zero metadata leakage."""
    base_events = {raw_column: 0.0 for raw_column in RAW_EVENT_TOTAL_COLUMNS}
    row_60_min = {
        **base_events,
        "minutes_played": 60.0,
        "event_total_duel": 3.0,
        "event_total_pass": 30.0,
    }
    row_90_min = {
        **base_events,
        "minutes_played": 90.0,
        "event_total_duel": 2.0,
        "event_total_pass": 50.0,
    }

    sample_df = pd.DataFrame([row_60_min, row_90_min])
    sample_df["player_id"] = [1, 2]
    sample_df["position"] = ["Right Back", "Left Back"]

    enriched_df = _add_per_90_columns(sample_df)
    assert all(column in enriched_df.columns for column in MODEL_FEATURE_COLUMNS)
    assert np.isclose(
        enriched_df.loc[0, "event_per_90_duel"], 4.5
    ), "3 duels / 60 min should be 4.5/90"
    assert np.isclose(
        enriched_df.loc[0, "event_per_90_pass"], 45.0
    ), "30 passes / 60 min should be 45/90"

    invalid_df = sample_df.copy()
    invalid_df.loc[0, "minutes_played"] = 0.0
    try:
        _add_per_90_columns(invalid_df)
    except ValueError:
        pass
    else:
        raise AssertionError("Expected ValueError for non-positive minutes_played")

    # Verify FeaturePreprocessor selects strictly MODEL_FEATURE_COLUMNS (no metadata leakage)
    # and imputes missing values using training medians.
    unscaled_preprocessor = FeaturePreprocessor(scale=False).fit(enriched_df)
    eval_with_nan = enriched_df.copy()
    eval_with_nan.loc[0, "event_per_90_duel"] = np.nan
    imputed = unscaled_preprocessor.transform(eval_with_nan)
    assert imputed.shape == (2, len(MODEL_FEATURE_COLUMNS))
    assert not np.isnan(imputed).any()
    duel_index = MODEL_FEATURE_COLUMNS.index("event_per_90_duel")
    assert np.isclose(imputed[0, duel_index], 3.25), "Median of [4.5, 2.0] should be 3.25"

    scaled_preprocessor = FeaturePreprocessor(scale=True).fit(enriched_df)
    transformed = scaled_preprocessor.transform(eval_with_nan)
    assert transformed.shape == (2, len(MODEL_FEATURE_COLUMNS))
    assert not np.isnan(transformed).any()

    try:
        FeaturePreprocessor(scale=True).transform(enriched_df)
    except RuntimeError:
        pass
    else:
        raise AssertionError("Expected RuntimeError when transforming before fit")

    print("[PASS] features.py self-test passed.")


def main() -> int:
    """CLI entry point for listing configured features or running self-tests."""
    parser = argparse.ArgumentParser(
        description="Feature preprocessing module & self-test."
    )
    parser.add_argument("--self-test", action="store_true", help="Run unit tests.")
    args = parser.parse_args()
    if args.self_test:
        run_self_test()
    else:
        print(f"Configured {len(MODEL_FEATURE_COLUMNS)} model features:")
        for feature_column in MODEL_FEATURE_COLUMNS:
            print(f"  - {feature_column}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
