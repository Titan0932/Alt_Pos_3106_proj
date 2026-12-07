"""Three modular position-recommendation methods sharing a single clean interface:
  1. FrequencyBaseline       : ranks supported roles by training-profile frequency
  2. NearestAverageBaseline  : ranks supported roles by Euclidean distance to standardized role means
  3. RandomForestRecommender : Random Forest classifier (default 300 trees) ranking by predicted probability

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

RANKING_COLUMNS: tuple[str, ...] = (
    "player_id",
    "method",
    "rank",
    "position",
    "score",
    "score_meaning",
)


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
        """Return a tidy DataFrame with columns `RANKING_COLUMNS`."""

    def _build_ranking_rows(
        self,
        player_id: int,
        scored_roles: list[tuple[str, float]],
    ) -> list[dict[str, Any]]:
        """Format one player's ordered `(position, score)` pairs into ranking records."""
        return [
            {
                "player_id": int(player_id),
                "method": self.method_name,
                "rank": rank,
                "position": position,
                "score": float(score),
                "score_meaning": self.score_meaning,
            }
            for rank, (position, score) in enumerate(scored_roles, start=1)
        ]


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
        """Count training-fold role occurrences sorted by frequency desc, then name asc.

        `X_train` and `sample_weight` are unused and accepted for interface compatibility.
        """
        role_counts = y_train.value_counts()
        self.ordered_roles = sorted(
            ((str(role), int(count)) for role, count in role_counts.items()),
            key=lambda role_count: (-role_count[1], role_count[0]),
        )
        return self

    def rank_players(
        self,
        X_eval: pd.DataFrame,
        player_ids: pd.Series | list[int],
        top_k: int = 5,
    ) -> pd.DataFrame:
        """Return the same top-K training-frequency roles for every evaluated player.

        `X_eval` is unused because rankings depend only on training counts.
        Scores represent raw training-profile counts (higher = more common), with
        alphabetical role name breaking ties.
        """
        top_roles = [
            (role, float(count)) for role, count in self.ordered_roles[:top_k]
        ]
        ranking_rows: list[dict[str, Any]] = []
        for player_id in player_ids:
            ranking_rows.extend(self._build_ranking_rows(player_id, top_roles))
        return pd.DataFrame(ranking_rows, columns=RANKING_COLUMNS)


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
        """Standardize training features and compute the mean centroid vector per role.

        `sample_weight` is unused; all training profiles contribute equally to role means.
        """
        scaled_features = self.preprocessor.fit_transform(X_train)
        role_labels = y_train.astype(str).to_numpy()
        self.role_centroids = {}
        for role in sorted(set(role_labels)):
            role_mask = role_labels == role
            self.role_centroids[role] = scaled_features[role_mask].mean(axis=0)
        return self

    def rank_players(
        self,
        X_eval: pd.DataFrame,
        player_ids: pd.Series | list[int],
        top_k: int = 5,
    ) -> pd.DataFrame:
        """Rank roles by ascending Euclidean distance to standardized role centroids.

        Lower scores indicate closer statistical resemblance; ties break
        alphabetically by position name.
        """
        scaled_features = self.preprocessor.transform(X_eval)
        role_names = sorted(self.role_centroids.keys())
        centroid_matrix = np.vstack([self.role_centroids[role] for role in role_names])

        ranking_rows: list[dict[str, Any]] = []
        for player_vector, player_id in zip(scaled_features, player_ids, strict=True):
            distances = np.linalg.norm(centroid_matrix - player_vector, axis=1)
            top_roles = _select_top_roles(
                role_names, distances, top_k, higher_is_better=False
            )
            ranking_rows.extend(self._build_ranking_rows(player_id, top_roles))
        return pd.DataFrame(ranking_rows, columns=RANKING_COLUMNS)


class RandomForestRecommender(BaseRecommender):
    """Random Forest classifier (default 300 trees) ranking roles by predicted probability."""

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
        """Fit the Random Forest classifier on imputed training features."""
        imputed_features = self.preprocessor.fit_transform(X_train)
        self.clf.fit(imputed_features, y_train.astype(str), sample_weight=sample_weight)
        self.feature_importances_ = {
            feature_name: round(float(importance), 4)
            for feature_name, importance in zip(
                MODEL_FEATURE_COLUMNS, self.clf.feature_importances_, strict=True
            )
        }
        return self

    def rank_players(
        self,
        X_eval: pd.DataFrame,
        player_ids: pd.Series | list[int],
        top_k: int = 5,
    ) -> pd.DataFrame:
        """Rank roles by descending predicted class probability.

        Higher scores indicate stronger predicted match; ties break
        alphabetically by position name.
        """
        imputed_features = self.preprocessor.transform(X_eval)
        class_probabilities = self.clf.predict_proba(imputed_features)
        role_names = [str(role) for role in self.clf.classes_]

        ranking_rows: list[dict[str, Any]] = []
        for player_probabilities, player_id in zip(
            class_probabilities, player_ids, strict=True
        ):
            top_roles = _select_top_roles(
                role_names, player_probabilities, top_k, higher_is_better=True
            )
            ranking_rows.extend(self._build_ranking_rows(player_id, top_roles))
        return pd.DataFrame(ranking_rows, columns=RANKING_COLUMNS)


def _select_top_roles(
    role_names: list[str],
    scores: np.ndarray,
    top_k: int,
    *,
    higher_is_better: bool,
    decimals: int = 4,
) -> list[tuple[str, float]]:
    """Return the top-K `(role, rounded_score)` pairs with alphabetical tie-breaking."""
    role_scores = [
        (role, float(score))
        for role, score in zip(role_names, scores, strict=True)
    ]
    if higher_is_better:
        role_scores.sort(key=lambda pair: (-pair[1], pair[0]))
    else:
        role_scores.sort(key=lambda pair: (pair[1], pair[0]))

    return [
        (role, round(score, decimals))
        for role, score in role_scores[:top_k]
    ]
