"""Load hourly order history and build forecasting features.

Forecast setup: every Monday we forecast the coming Monday-Sunday week using
only data up to the previous Sunday. So every feature for an hour in week W
is built from week W-1 or earlier: no leakage from the week being predicted.
"""

from __future__ import annotations

from pathlib import Path

import holidays
import numpy as np
import pandas as pd

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
HOURLY_CSV = DATA_DIR / "hourly_orders.csv"
WEATHER_CSV = DATA_DIR / "weather_hourly.csv"

LAG_WEEKS = (1, 2, 3, 4)
FEATURES = [
    "hour",
    "dow",
    "store_code",
    "is_holiday",
    "level",
    *[f"lag_{w}w_rel" for w in LAG_WEEKS],
    "lag_mean_rel",
    "hour_share",
]
# Weather for the hour being forecast. In a backtest these are the observed values,
# i.e. a perfect weather forecast; in production you'd feed Open-Meteo's 7-day forecast.
WEATHER_FEATURES = ["temperature_2m", "precipitation", "rain", "temp_anomaly"]


def load_hourly(path: Path = HOURLY_CSV) -> pd.DataFrame:
    df = pd.read_csv(path, parse_dates=["timestamp"])
    return df.sort_values(["store", "timestamp"]).reset_index(drop=True)


def week_start(ts: pd.Series) -> pd.Series:
    """Monday 00:00 of the week each timestamp falls in."""
    d = ts.dt.normalize()
    return d - pd.to_timedelta(d.dt.dayofweek, unit="D")


def build_features(df: pd.DataFrame, weather: pd.DataFrame | None = None) -> pd.DataFrame:
    """Add model features to hourly rows. Rows without 4 weeks of history get NaN lags."""
    df = df.copy()
    df["hour"] = df["timestamp"].dt.hour
    df["dow"] = df["timestamp"].dt.dayofweek
    df["week"] = week_start(df["timestamp"])
    df["store_code"] = df["store"].astype("category").cat.codes

    years = sorted(df["timestamp"].dt.year.unique())
    us_holidays = holidays.US(years=years)
    df["is_holiday"] = df["timestamp"].dt.date.map(lambda d: d in us_holidays).astype(int)

    # Same hour, same weekday, N weeks ago.
    keyed = df.set_index(["store", "timestamp"])["orders"]
    for w in LAG_WEEKS:
        prev = df["timestamp"] - pd.Timedelta(weeks=w)
        idx = pd.MultiIndex.from_arrays([df["store"], prev])
        df[f"lag_{w}w"] = keyed.reindex(idx).to_numpy()

    # Store "level" = average orders per open hour in the previous full week.
    weekly = df.groupby(["store", "week"])["orders"].mean().rename("week_mean").reset_index()
    weekly["week"] = weekly["week"] + pd.Timedelta(weeks=1)
    df = df.merge(weekly.rename(columns={"week_mean": "level"}), on=["store", "week"], how="left")

    # Trees can't extrapolate a growing trend, so lags are expressed relative to
    # the recent level and the model predicts orders / level. See model.py.
    level = df["level"].replace(0, np.nan)
    for w in LAG_WEEKS:
        df[f"lag_{w}w_rel"] = df[f"lag_{w}w"] / level
    df["lag_mean_rel"] = df[[f"lag_{w}w_rel" for w in LAG_WEEKS]].mean(axis=1)

    # Typical share of a store's hourly demand at this hour/weekday (from lag weeks).
    df["hour_share"] = df[[f"lag_{w}w" for w in LAG_WEEKS]].mean(axis=1) / level

    if weather is not None:
        df = df.merge(weather_features(weather), on="timestamp", how="left")
    return df


def weather_features(weather: pd.DataFrame) -> pd.DataFrame:
    """Raw hourly weather -> model features.

    rain: at least 0.5 mm of precipitation that hour
    temp_anomaly: temperature minus the trailing 7-day average (unusually warm/cold)
    """
    w = weather.sort_values("timestamp").reset_index(drop=True).copy()
    w["rain"] = (w["precipitation"] >= 0.5).astype(int)
    w["temp_anomaly"] = w["temperature_2m"] - w["temperature_2m"].rolling(168, min_periods=24).mean()
    return w[["timestamp", *WEATHER_FEATURES]]


def load_weather(path: Path = WEATHER_CSV) -> pd.DataFrame | None:
    if not path.exists():
        return None
    return pd.read_csv(path, parse_dates=["timestamp"])
