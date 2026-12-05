import numpy as np
import pandas as pd
import pytest

from mise.forecast.backtest import rolling_backtest, summarize
from mise.forecast.data import build_features, load_hourly
from mise.forecast.model import orders_to_staff
from mise.forecast.predict import forecast_week
from mise.forecast.data import load_weather, weather_features
from mise.forecast.weather import parse_open_meteo


@pytest.fixture(scope="module")
def hourly():
    return load_hourly()


@pytest.fixture(scope="module")
def feats(hourly):
    return build_features(hourly)


def test_dataset_loaded(hourly):
    assert set(hourly["store"]) == {"Astoria", "Hell's Kitchen", "Lower Manhattan"}
    assert hourly["orders"].sum() > 140_000


def test_lags_only_use_the_past(feats):
    row = feats.dropna(subset=["lag_1w"]).iloc[500]
    week_ago = feats[(feats["store"] == row["store"]) & (feats["timestamp"] == row["timestamp"] - pd.Timedelta(weeks=1))]
    assert week_ago["orders"].iloc[0] == row["lag_1w"]
    # Level comes from the previous week, never the current one.
    prev = feats[(feats["store"] == row["store"]) & (feats["week"] == row["week"] - pd.Timedelta(weeks=1))]
    assert row["level"] == pytest.approx(prev["orders"].mean())


def test_orders_to_staff():
    assert orders_to_staff([0, 19, 20, 21, 61], orders_per_staff=20, min_staff=1).tolist() == [1, 1, 1, 2, 4]


def test_lightgbm_beats_baseline(feats):
    weekly, preds = rolling_backtest(feats, n_weeks=3)
    summary = summarize(weekly, preds, 20, 1)
    assert summary.loc["lightgbm", "wape"] < summary.loc["same_as_last_week", "wape"]


def test_forecast_week_shape(hourly):
    fc = forecast_week("Astoria", history=hourly)
    hours = fc.close_hour - fc.open_hour
    assert fc.week_start.day_of_week == 0
    assert np.array(fc.orders).shape == (7, hours)
    assert np.array(fc.staff_needed).min() >= 1


def test_forecast_rejects_unknown_store(hourly):
    with pytest.raises(ValueError):
        forecast_week("Nowhere", history=hourly)


def test_parse_open_meteo():
    payload = {
        "hourly": {
            "time": ["2023-01-01T00:00", "2023-01-01T01:00"],
            "temperature_2m": [3.1, 2.8],
            "precipitation": [0.0, 0.4],
        }
    }
    df = parse_open_meteo(payload)
    assert list(df.columns) == ["timestamp", "temperature_2m", "precipitation"]
    assert df["precipitation"].iloc[1] == 0.4


def test_weather_features():
    w = pd.DataFrame({
        "timestamp": pd.date_range("2023-01-01", periods=200, freq="h"),
        "temperature_2m": [5.0] * 199 + [15.0],
        "precipitation": [0.0] * 198 + [0.6, 0.1],
    })
    f = weather_features(w)
    assert f["rain"].tolist()[-2:] == [1, 0]
    assert f["temp_anomaly"].iloc[-1] > 9  # 10 degrees above a week of 5s
    assert np.isnan(f["temp_anomaly"].iloc[0])  # not enough history yet


def test_weather_data_covers_sales(hourly):
    w = load_weather()
    assert w is not None
    assert w["timestamp"].min() <= hourly["timestamp"].min()
    assert w["timestamp"].max() >= hourly["timestamp"].max() + pd.Timedelta(days=7)
    assert not w.isna().any().any()


def test_backtest_with_weather_adds_model(hourly):
    feats = build_features(hourly, load_weather())
    weekly, _ = rolling_backtest(feats, n_weeks=1, use_weather=True)
    assert set(weekly["model"]) == {"same_as_last_week", "four_week_average", "lightgbm", "lightgbm_weather"}


def test_forecast_week_with_weather(hourly):
    fc = forecast_week("Astoria", history=hourly, use_weather=True)
    assert np.array(fc.orders).shape == (7, fc.close_hour - fc.open_hour)
