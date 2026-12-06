"""Three modular position-recommendation methods sharing a single clean interface:
  1. FrequencyBaseline       : ranks supported roles by training-profile frequency
  2. NearestAverageBaseline  : ranks supported roles by Euclidean distance to standardized role means
  3. RandomForestRecommender : 300-tree RandomForestClassifier ranking by predicted probability

All three rank the exact same candidate roles (`supported_roles`) and sort ties
deterministically (alphabetically by position name).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier

from modeling.config import MODEL_FEATURE_COLUMNS
from modeling.features import FeaturePreprocessor


class BaseRecommender(ABC):
    """Common interface for all position recommendation models."""

    method_name: str
    score_meaning: str

    @abstractmethod
    def fit(
        self,
        X_train: pd.DataFrame,
        y_train: pd.Series,
        sample_weight: np.ndarray | None = None,
    ) -> BaseRecommender:
        """Fit the recommender on training-fold position profiles only."""

    @abstractmethod
    def rank_players(
        self,
        X_eval: pd.DataFrame,
        player_ids: pd.Series | list[int],
        top_k: int = 5,
    ) -> pd.DataFrame:
        """Return a tidy DataFrame: [player_id, method, rank, position, score, score_meaning]."""


class FrequencyBaseline(BaseRecommender):
    """Suggests the most common supported roles in the training fold for every player."""

    method_name = "frequency_baseline"
    score_meaning = "training_profile_count (higher = more common)"

    def __init__(self) -> None:
        self.ordered_roles: list[tuple[str, int]] = []

    def fit(
        self,
        X_train: pd.DataFrame,
        y_train: pd.Series,
        sample_weight: np.ndarray | None = None,
    ) -> FrequencyBaseline:
        counts = y_train.value_counts()
        self.ordered_roles = sorted(
            ((str(role), int(cnt)) for role, cnt in counts.items()),
            key=lambda item: (-item[1], item[0]),
        )
        return self

    def rank_players(
        self,
        X_eval: pd.DataFrame,
        player_ids: pd.Series | list[int],
        top_k: int = 5,
    ) -> pd.DataFrame:
        top_roles = self.ordered_roles[:top_k]
        rows: list[dict[str, Any]] = []
        for pid in player_ids:
            for rank_idx, (role, count) in enumerate(top_roles, start=1):
                rows.append(
                    {
                        "player_id": int(pid),
                        "method": self.method_name,
                        "rank": rank_idx,
                        "position": role,
                        "score": float(count),
                        "score_meaning": self.score_meaning,
                    }
                )
        return pd.DataFrame(rows)


class NearestAverageBaseline(BaseRecommender):
    """Standardizes features on train, averages per role, and ranks by Euclidean distance."""

    method_name = "nearest_average_baseline"
    score_meaning = "euclidean_distance (smaller = closer to role average)"

    def __init__(self) -> None:
        self.preprocessor = FeaturePreprocessor(scale=True)
        self.role_centroids: dict[str, np.ndarray] = {}

    def fit(
        self,
        X_train: pd.DataFrame,
        y_train: pd.Series,
        sample_weight: np.ndarray | None = None,
    ) -> NearestAverageBaseline:
        X_scaled = self.preprocessor.fit_transform(X_train)
        y_arr = y_train.astype(str).to_numpy()
        self.role_centroids = {}
        for role in sorted(set(y_arr)):
            mask = y_arr == role
            self.role_centroids[role] = X_scaled[mask].mean(axis=0)
        return self

    def rank_players(
        self,
        X_eval: pd.DataFrame,
        player_ids: pd.Series | list[int],
        top_k: int = 5,
    ) -> pd.DataFrame:
        X_scaled = self.preprocessor.transform(X_eval)
        roles = sorted(self.role_centroids.keys())
        centroid_matrix = np.vstack([self.role_centroids[r] for r in roles])

        rows: list[dict[str, Any]] = []
        for row_vec, pid in zip(X_scaled, player_ids):
            dists = np.linalg.norm(centroid_matrix - row_vec, axis=1)
            paired = sorted(
                ((float(dist), role) for dist, role in zip(dists, roles)),
                key=lambda item: (item[0], item[1]),
            )
            for rank_idx, (dist, role) in enumerate(paired[:top_k], start=1):
                rows.append(
                    {
                        "player_id": int(pid),
                        "method": self.method_name,
                        "rank": rank_idx,
                        "position": role,
                        "score": round(dist, 4),
                        "score_meaning": self.score_meaning,
                    }
                )
        return pd.DataFrame(rows)


class RandomForestRecommender(BaseRecommender):
    """300-tree Random Forest classifier ranking roles by predicted class probability."""

    method_name = "random_forest"
    score_meaning = "predicted_probability (higher = stronger match)"

    def __init__(
        self,
        n_estimators: int = 300,
        max_depth: int | None = None,
        min_samples_leaf: int = 1,
        class_weight: str | None = None,
        random_state: int = 42,
    ) -> None:
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.min_samples_leaf = min_samples_leaf
        self.class_weight = class_weight
        self.random_state = random_state

        self.preprocessor = FeaturePreprocessor(scale=False)
        self.clf = RandomForestClassifier(
            n_estimators=n_estimators,
            max_depth=max_depth,
            min_samples_leaf=min_samples_leaf,
            class_weight=class_weight,
            random_state=random_state,
            n_jobs=-1,
        )
        self.feature_importances_: dict[str, float] = {}

    def fit(
        self,
        X_train: pd.DataFrame,
        y_train: pd.Series,
        sample_weight: np.ndarray | None = None,
    ) -> RandomForestRecommender:
        X_imp = self.preprocessor.fit_transform(X_train)
        self.clf.fit(X_imp, y_train.astype(str), sample_weight=sample_weight)
        self.feature_importances_ = {
            col: round(float(imp), 4)
            for col, imp in zip(MODEL_FEATURE_COLUMNS, self.clf.feature_importances_)
        }
        return self

    def rank_players(
        self,
        X_eval: pd.DataFrame,
        player_ids: pd.Series | list[int],
        top_k: int = 5,
    ) -> pd.DataFrame:
        X_imp = self.preprocessor.transform(X_eval)
        probs = self.clf.predict_proba(X_imp)
        classes = [str(c) for c in self.clf.classes_]

        rows: list[dict[str, Any]] = []
        for prob_vec, pid in zip(probs, player_ids):
            paired = sorted(
                ((float(p), role) for p, role in zip(prob_vec, classes)),
                key=lambda item: (-item[0], item[1]),
            )
            for rank_idx, (prob, role) in enumerate(paired[:top_k], start=1):
                rows.append(
                    {
                        "player_id": int(pid),
                        "method": self.method_name,
                        "rank": rank_idx,
                        "position": role,
                        "score": round(prob, 4),
                        "score_meaning": self.score_meaning,
                    }
                )
        return pd.DataFrame(rows)
