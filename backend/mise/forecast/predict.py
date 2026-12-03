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
    """Forecast Monday-Sunday starting at `start` (default: the week after the data ends).

    Trains on all history before `start`, exactly like the backtest.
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

    return WeekForecast(
        store=store,
        week_start=start,
        open_hour=open_hour,
        close_hour=close_hour,
        orders=np.round(orders, 1).tolist(),
        revenue=np.round(orders * ticket, 2).tolist(),
        staff_needed=staff.tolist(),
    )
