"""Forecast a future week for one store and turn it into solver demand."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .data import build_features, load_hourly, load_weather, week_start
from .model import LightGBMForecaster, orders_to_staff


@dataclass
class WeekForecast:
    store: str
    week_start: pd.Timestamp
    open_hour: int
    close_hour: int  # exclusive
    orders: list[list[float]]  # [day][hour_index]
    revenue: list[list[float]]  # predicted sales $, [day][hour_index]
    staff_needed: list[list[int]]  # [day][hour_index]
    # Past weeks only: what actually happened, for comparison (None if the week isn't fully in the data).
    actual_orders: list[list[float]] | None = None
    actual_staff_needed: list[list[int]] | None = None


# A week needs this many weeks of history before it: 4 for the lag features plus
# a couple of weeks to train on.
MIN_HISTORY_WEEKS = 6


def available_weeks(history: pd.DataFrame) -> list[pd.Timestamp]:
    """Mondays that can be forecast: from MIN_HISTORY_WEEKS after the data starts
    up to the week containing the last day of data."""
    first = week_start(pd.Series([history["timestamp"].min()])).iloc[0]
    if history["timestamp"].min().normalize() != first:  # data starts mid-week
        first += pd.Timedelta(weeks=1)
    last = week_start(pd.Series([history["timestamp"].max()])).iloc[0]
    return list(pd.date_range(first + pd.Timedelta(weeks=MIN_HISTORY_WEEKS), last, freq="7D"))


def store_hours(history: pd.DataFrame, store: str) -> tuple[int, int]:
    hours = history.loc[history["store"] == store, "timestamp"].dt.hour
    return int(hours.min()), int(hours.max()) + 1


def forecast_week(
    store: str,
    start: pd.Timestamp | str | None = None,
    history: pd.DataFrame | None = None,
    orders_per_staff: float = 20,
    min_staff: int = 1,
    use_weather: bool = False,
) -> WeekForecast:
    """Forecast Monday-Sunday starting at `start` (default: the latest week in the data).

    Trains on all history before `start`, exactly like the backtest, so past weeks
    are honest "what would we have predicted" runs.
    """
    history = load_hourly() if history is None else history
    if store not in set(history["store"]):
        raise ValueError(f"unknown store {store!r}; choose from {sorted(history['store'].unique())}")

    last = history["timestamp"].max()
    if start is None:
        start = week_start(pd.Series([last + pd.Timedelta(days=1)])).iloc[0]
    start = pd.Timestamp(start).normalize()
    if start.day_of_week != 0:
        raise ValueError("week must start on a Monday")
    weeks = available_weeks(history)
    if not weeks[0] <= start <= weeks[-1] + pd.Timedelta(weeks=1):
        raise ValueError(f"pick a week from {weeks[0]:%Y-%m-%d} to {weeks[-1]:%Y-%m-%d}")

    open_hour, close_hour = store_hours(history, store)
    past = history[history["timestamp"] < start]

    # Future rows (orders unknown) for every store, so features line up.
    future = []
    for s in past["store"].unique():
        o, c = store_hours(history, s)
        for d in range(7):
            for h in range(o, c):
                future.append({"store": s, "timestamp": start + pd.Timedelta(days=d, hours=h)})
    future_df = pd.DataFrame(future).assign(orders=np.nan, items=np.nan, revenue=np.nan)

    weather = load_weather() if use_weather else None
    feats = build_features(pd.concat([past, future_df], ignore_index=True), weather)
    train = feats[feats["timestamp"] < start]
    week = feats[(feats["timestamp"] >= start) & (feats["store"] == store)].copy()

    # Rows inside a missing week (data gap) can't be forecast from 1-week lags; fall back to level.
    model = LightGBMForecaster(use_weather=use_weather).fit(train)
    week["pred"] = model.predict(week.assign(level=week["level"].fillna(train["orders"].mean())))

    # Average revenue per order for this store (recent 4 weeks) -> predicted sales.
    recent = past[(past["store"] == store) & (past["timestamp"] >= start - pd.Timedelta(weeks=4))]
    ticket = recent["revenue"].sum() / max(recent["orders"].sum(), 1)

    n_hours = close_hour - open_hour
    orders = np.zeros((7, n_hours))
    for _, r in week.iterrows():
        orders[r["timestamp"].day_of_week, r["timestamp"].hour - open_hour] = r["pred"]
    staff = orders_to_staff(orders, orders_per_staff, min_staff)

    actual = None
    rows = history[(history["store"] == store) & (history["timestamp"] >= start)
                   & (history["timestamp"] < start + pd.Timedelta(days=7))]
    if rows["timestamp"].dt.date.nunique() == 7:
        actual = np.zeros((7, n_hours))
        for ts, n in zip(rows["timestamp"], rows["orders"]):
            actual[ts.day_of_week, ts.hour - open_hour] = n

    return WeekForecast(
        store=store,
        week_start=start,
        open_hour=open_hour,
        close_hour=close_hour,
        orders=np.round(orders, 1).tolist(),
        revenue=np.round(orders * ticket, 2).tolist(),
        staff_needed=staff.tolist(),
        actual_orders=None if actual is None else actual.tolist(),
        actual_staff_needed=None if actual is None else orders_to_staff(actual, orders_per_staff, min_staff).tolist(),
    )
