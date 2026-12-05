"""Demand models: a LightGBM forecaster and the "same as last week" baseline."""

from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd

from .data import FEATURES, WEATHER_FEATURES


class SameAsLastWeek:
    """Baseline: next week's hour = the same hour last week."""

    name = "same_as_last_week"

    def fit(self, train: pd.DataFrame) -> "SameAsLastWeek":
        return self

    def predict(self, rows: pd.DataFrame) -> np.ndarray:
        return rows["lag_1w"].fillna(rows["level"]).to_numpy(dtype=float)


class FourWeekAverage:
    """Stronger baseline: average of the same hour over the last 4 weeks."""

    name = "four_week_average"

    def fit(self, train: pd.DataFrame) -> "FourWeekAverage":
        return self

    def predict(self, rows: pd.DataFrame) -> np.ndarray:
        lags = rows[["lag_1w", "lag_2w", "lag_3w", "lag_4w"]]
        return lags.mean(axis=1).fillna(rows["level"]).to_numpy(dtype=float)


class LightGBMForecaster:
    """Gradient-boosted trees on calendar + lag features.

    Predicts orders relative to the store's recent level (orders / level), then
    scales back up. This lets the model learn the daily/weekly shape while the
    level carries the trend, which trees cannot extrapolate on their own.
    """

    name = "lightgbm"

    def __init__(self, use_weather: bool = False, seed: int = 0, **params):
        self.use_weather = use_weather
        self.name = "lightgbm_weather" if use_weather else "lightgbm"
        self.params = {
            "objective": "regression_l1",
            "learning_rate": 0.05,
            "num_leaves": 15,
            "min_data_in_leaf": 20,
            "feature_fraction": 0.9,
            "bagging_fraction": 0.8,
            "bagging_freq": 1,
            "seed": seed,
            "deterministic": True,
            "verbose": -1,
            **params,
        }
        self.num_rounds = 400
        self.booster: lgb.Booster | None = None

    @property
    def features(self) -> list[str]:
        return FEATURES + (WEATHER_FEATURES if self.use_weather else [])

    def fit(self, train: pd.DataFrame) -> "LightGBMForecaster":
        train = train.dropna(subset=["level", "lag_4w"])
        train = train[train["level"] > 0]
        target = train["orders"] / train["level"]
        ds = lgb.Dataset(train[self.features], label=target, categorical_feature=["store_code"])
        self.booster = lgb.train(self.params, ds, num_boost_round=self.num_rounds)
        return self

    def predict(self, rows: pd.DataFrame) -> np.ndarray:
        assert self.booster is not None, "call fit() first"
        rel = self.booster.predict(rows[self.features])
        return np.clip(rel * rows["level"].to_numpy(dtype=float), 0, None)


def orders_to_staff(orders, orders_per_staff: float = 20, min_staff: int = 1) -> np.ndarray:
    """Convert orders per hour into staff needed (e.g. 1 person per 20 orders/hour)."""
    orders = np.asarray(orders, dtype=float)
    return np.maximum(min_staff, np.ceil(orders / orders_per_staff)).astype(int)
