"""Rolling weekly backtest: train on everything before week W, forecast week W."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .model import FourWeekAverage, LightGBMForecaster, SameAsLastWeek, orders_to_staff


@dataclass
class Scores:
    mae: float
    wape: float  # weighted absolute percentage error = sum|err| / sum(actual)
    staff_exact: float  # share of hours where predicted staff == actual staff needed
    understaff_hours: int  # staff-hours short vs. what actual demand needed
    overstaff_hours: int


def score(actual: np.ndarray, pred: np.ndarray, orders_per_staff: float, min_staff: int) -> Scores:
    err = np.abs(actual - pred)
    need = orders_to_staff(actual, orders_per_staff, min_staff)
    plan = orders_to_staff(pred, orders_per_staff, min_staff)
    return Scores(
        mae=float(err.mean()),
        wape=float(err.sum() / max(actual.sum(), 1)),
        staff_exact=float((need == plan).mean()),
        understaff_hours=int(np.clip(need - plan, 0, None).sum()),
        overstaff_hours=int(np.clip(plan - need, 0, None).sum()),
    )


def rolling_backtest(
    feats: pd.DataFrame,
    n_weeks: int = 8,
    use_weather: bool = False,
    orders_per_staff: float = 20,
    min_staff: int = 1,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Returns (per-week scores, all predictions)."""
    # Only full weeks with 4 weeks of history are forecastable.
    counts = feats.groupby("week")["timestamp"].apply(lambda s: s.dt.date.nunique())
    full_weeks = counts[counts == 7].index
    eligible = [w for w in full_weeks if feats.loc[feats["week"] == w, "lag_4w"].notna().all()]
    test_weeks = sorted(eligible)[-n_weeks:]

    rows, preds = [], []
    for w in test_weeks:
        train = feats[feats["week"] < w]
        test = feats[feats["week"] == w]
        actual = test["orders"].to_numpy(dtype=float)
        models = [SameAsLastWeek(), FourWeekAverage(), LightGBMForecaster()]
        if use_weather:
            models.append(LightGBMForecaster(use_weather=True))
        for model in models:
            p = model.fit(train).predict(test)
            s = score(actual, p, orders_per_staff, min_staff)
            rows.append({"week": w.date(), "model": model.name, **s.__dict__})
            preds.append(test[["store", "timestamp", "orders"]].assign(model=model.name, pred=p))
    return pd.DataFrame(rows), pd.concat(preds, ignore_index=True)


def summarize(weekly: pd.DataFrame, preds: pd.DataFrame, orders_per_staff: float, min_staff: int) -> pd.DataFrame:
    out = []
    for name, g in preds.groupby("model"):
        s = score(g["orders"].to_numpy(float), g["pred"].to_numpy(float), orders_per_staff, min_staff)
        out.append({"model": name, **s.__dict__})
    return pd.DataFrame(out).set_index("model")
