"""Glue: forecast a store's week, then build a solver request from it."""

from __future__ import annotations

from functools import lru_cache

import pandas as pd

from .fake_data import fake_staff
from .forecast.data import load_hourly
from .forecast.predict import WeekForecast, forecast_week
from .models import Rules, ScheduleRequest, Staff


@lru_cache(maxsize=1)
def history() -> pd.DataFrame:
    return load_hourly()


def stores() -> list[dict]:
    h = history()
    out = []
    for store, g in h.groupby("store"):
        hours = g["timestamp"].dt.hour
        out.append({
            "name": store,
            "open_hour": int(hours.min()),
            "close_hour": int(hours.max()) + 1,
            "first_day": g["timestamp"].min().date().isoformat(),
            "last_day": g["timestamp"].max().date().isoformat(),
        })
    return out


@lru_cache(maxsize=64)
def cached_forecast(store: str, week_start: str | None, orders_per_staff: float, min_staff: int,
                    use_weather: bool = False) -> WeekForecast:
    return forecast_week(store, week_start, history(), orders_per_staff, min_staff, use_weather)


def request_from_forecast(
    fc: WeekForecast,
    staff: list[Staff] | None = None,
    n_staff: int = 12,
    seed: int = 0,
    **rule_overrides,
) -> ScheduleRequest:
    rules = Rules(open_hour=fc.open_hour, close_hour=fc.close_hour, **rule_overrides)
    if staff is None:
        staff = fake_staff(n_staff, seed, fc.open_hour, fc.close_hour)
    return ScheduleRequest(
        staff=staff,
        demand=fc.staff_needed,
        rules=rules,
        forecast_orders=fc.orders,
        forecast_revenue=fc.revenue,
    )
