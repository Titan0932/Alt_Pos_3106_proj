"""Train-only feature preprocessing for all position-recommendation models.

Per-90 model features (`event_per_90_*`) are discovered dynamically from the
input CSV and populated by `modeling.data_loader.load_tables()`.
`FeaturePreprocessor` strictly selects those `event_per_90_*` columns, imputes
missing values with training medians, and optionally standardizes features so
metadata and raw totals never leak into models.

Run self-test from the repository root:
    python3 -m modeling.features --self-test
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler

from modeling.config import (
    EVENT_PER_90_PREFIX,
    PIPELINE_CONFIG_PATH,
    extract_event_per_90_columns,
    extract_event_total_columns,
    load_config,
    resolve_input_csv,
)
from modeling.data_loader import _add_per_90_columns


class FeaturePreprocessor:
    """Fills missing values with training medians and optionally standardizes features."""

    def __init__(
        self,
        scale: bool = True,
        feature_columns: Sequence[str] | None = None,
    ) -> None:
        self.scale = scale
        self._configured_feature_columns = (
            list(feature_columns) if feature_columns is not None else None
        )
        self.feature_columns_: list[str] = []
        self.imputer = SimpleImputer(strategy="median")
        self.scaler = StandardScaler() if scale else None
        self.is_fitted = False

    def fit_transform(self, X_train: pd.DataFrame) -> np.ndarray:
        """Learn medians (and scaling stats) from training rows and transform them."""
        feature_columns = (
            list(self._configured_feature_columns)
            if self._configured_feature_columns is not None
            else extract_event_per_90_columns(X_train.columns)
        )
        if not feature_columns:
            raise ValueError(
                f"No feature columns starting with {EVENT_PER_90_PREFIX!r} found in X_train."
            )
        missing_columns = [col for col in feature_columns if col not in X_train.columns]
        if missing_columns:
            raise ValueError(
                f"Missing expected feature columns in X_train: {missing_columns}"
            )

        self.feature_columns_ = feature_columns
        features = self.imputer.fit_transform(X_train[self.feature_columns_])
        if self.scaler is not None:
            features = self.scaler.fit_transform(features)
        self.is_fitted = True
        return features

    def transform(self, X: pd.DataFrame) -> np.ndarray:
        """Apply the already-learned medians (and scaling) to new rows."""
        if not self.is_fitted:
            raise RuntimeError("FeaturePreprocessor must be fit on training data first")

        missing_columns = [col for col in self.feature_columns_ if col not in X.columns]
        if missing_columns:
            raise ValueError(
                f"Missing expected feature columns in X: {missing_columns}"
            )

        features = self.imputer.transform(X[self.feature_columns_])
        if self.scaler is not None:
            features = self.scaler.transform(features)
        return features

    def fit(self, X_train: pd.DataFrame) -> FeaturePreprocessor:
        """Learn preprocessing stats from training rows."""
        self.fit_transform(X_train)
        return self


def run_self_test() -> None:
    """Verify dynamic per-90 rate calculation, median imputation, scaling, and zero leakage."""
    sample_df = pd.DataFrame(
        [
            {
                "player_id": 1,
                "player_name": "Player A",
                "position": "Right Back",
                "minutes_played": 60.0,
                "event_total_tackle_attempts": 3.0,
                "event_total_pass_attempts": 30.0,
                "event_total_xG": 0.2,
            },
            {
                "player_id": 2,
                "player_name": "Player B",
                "position": "Left Back",
                "minutes_played": 90.0,
                "event_total_tackle_attempts": 2.0,
                "event_total_pass_attempts": 50.0,
                "event_total_xG": 0.5,
            },
        ]
    )

    enriched_df = _add_per_90_columns(sample_df)
    expected_features = [
        "event_per_90_tackle_attempts",
        "event_per_90_pass_attempts",
        "event_per_90_xG",
    ]
    assert extract_event_per_90_columns(enriched_df.columns) == expected_features
    assert np.isclose(
        enriched_df.loc[0, "event_per_90_tackle_attempts"], 4.5
    ), "3 tackles / 60 min should be 4.5/90"
    assert np.isclose(
        enriched_df.loc[0, "event_per_90_pass_attempts"], 45.0
    ), "30 passes / 60 min should be 45/90"
    assert np.isclose(
        enriched_df.loc[0, "event_per_90_xG"], 0.3
    ), "0.2 xG / 60 min should be 0.3/90"

    invalid_df = sample_df.copy()
    invalid_df.loc[0, "minutes_played"] = 0.0
    try:
        _add_per_90_columns(invalid_df)
    except ValueError:
        pass
    else:
        raise AssertionError("Expected ValueError for non-positive minutes_played")

    # Verify FeaturePreprocessor selects strictly `event_per_90_*` columns (no metadata
    # or raw total leakage) and imputes missing values using training medians.
    unscaled_preprocessor = FeaturePreprocessor(scale=False).fit(enriched_df)
    assert unscaled_preprocessor.feature_columns_ == expected_features
    eval_with_nan = enriched_df.copy()
    eval_with_nan.loc[0, "event_per_90_tackle_attempts"] = np.nan
    imputed = unscaled_preprocessor.transform(eval_with_nan)
    assert imputed.shape == (2, len(expected_features))
    assert not np.isnan(imputed).any()
    assert np.isclose(imputed[0, 0], 3.25), "Median of [4.5, 2.0] should be 3.25"

    scaled_preprocessor = FeaturePreprocessor(scale=True).fit(enriched_df)
    transformed = scaled_preprocessor.transform(eval_with_nan)
    assert transformed.shape == (2, len(expected_features))
    assert not np.isnan(transformed).any()

    try:
        FeaturePreprocessor(scale=True).transform(enriched_df)
    except RuntimeError:
        pass
    else:
        raise AssertionError("Expected RuntimeError when transforming before fit")

    print("[PASS] features.py self-test passed.")


def main() -> int:
    """CLI entry point for listing discovered CSV features or running self-tests."""
    parser = argparse.ArgumentParser(
        description="Feature preprocessing module & self-test."
    )
    parser.add_argument("--self-test", action="store_true", help="Run unit tests.")
    parser.add_argument(
        "--input-csv",
        type=Path,
        help="Override path to the extracted player-position stats CSV",
    )
    parser.add_argument("--config", type=Path, default=PIPELINE_CONFIG_PATH)
    args = parser.parse_args()
    if args.self_test:
        run_self_test()
    else:
        config = load_config(args.config)
        input_csv = resolve_input_csv(config, args.input_csv)
        header_columns = list(pd.read_csv(input_csv, nrows=0).columns)
        total_columns = extract_event_total_columns(header_columns)
        per_90_columns = extract_event_per_90_columns(header_columns)
        print(
            f"Discovered {len(total_columns)} total and {len(per_90_columns)} per-90 "
            f"event columns in {input_csv}:"
        )
        for feature_column in per_90_columns:
            print(f"  - {feature_column}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
