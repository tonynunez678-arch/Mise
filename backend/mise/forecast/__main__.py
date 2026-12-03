"""Run the forecast backtest and write a report.

    python -m mise.forecast              # 8-week rolling backtest
    python -m mise.forecast --weeks 12
    python -m mise.forecast --weather    # needs data/weather_hourly.csv
"""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from .backtest import rolling_backtest, summarize
from .data import build_features, load_hourly, load_weather

REPORT = Path(__file__).resolve().parents[3] / "reports" / "forecast_backtest.md"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--weeks", type=int, default=8)
    ap.add_argument("--orders-per-staff", type=float, default=20)
    ap.add_argument("--min-staff", type=int, default=1)
    ap.add_argument("--weather", action="store_true")
    ap.add_argument("--no-report", action="store_true")
    args = ap.parse_args()

    weather = load_weather() if args.weather else None
    if args.weather and weather is None:
        ap.error("data/weather_hourly.csv not found; run python -m mise.forecast.weather first")

    hourly = load_hourly()
    feats = build_features(hourly, weather)
    weekly, preds = rolling_backtest(
        feats, args.weeks, args.weather, args.orders_per_staff, args.min_staff
    )
    summary = summarize(weekly, preds, args.orders_per_staff, args.min_staff)

    base = summary.loc["same_as_last_week", "wape"]
    avg4 = summary.loc["four_week_average", "wape"]
    lgbm = summary.loc["lightgbm", "wape"]
    vs_last = (base - lgbm) / base
    vs_avg = (avg4 - lgbm) / avg4

    table = summary.round(3).to_markdown()
    daily = preds.assign(day=preds["timestamp"].dt.date).groupby(["model", "store", "day"])[["orders", "pred"]].sum()
    daily_wape = daily.groupby("model").apply(lambda g: (g["orders"] - g["pred"]).abs().sum() / g["orders"].sum())
    print(table)
    print(f"\nLightGBM WAPE is {vs_last:.1%} lower than same-as-last-week "
          f"and {vs_avg:.1%} lower than the 4-week average.")

    if args.no_report:
        return
    stores = ", ".join(sorted(hourly["store"].unique()))
    weekly_lgbm = weekly.pivot(index="week", columns="model", values="wape").round(3)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(
        f"""# Forecast backtest

_Generated {date.today().isoformat()} by `python -m mise.forecast --weeks {args.weeks}`_

**Data:** Maven Analytics Coffee Shop Sales: {len(hourly):,} store-hours, {int(hourly['orders'].sum()):,} orders,
{hourly['timestamp'].min():%b %d %Y} to {hourly['timestamp'].max():%b %d %Y}. Stores: {stores}.

**Setup:** rolling weekly backtest over the last {args.weeks} full weeks. For each week, every model is
trained only on data before that Monday and forecasts all 7 days hour by hour (one-week-ahead).
Weather features: {"on" if args.weather else "off"}.
Staffing converts orders to people at 1 per {args.orders_per_staff:g} orders/hour (minimum {args.min_staff}).

## Overall

{table}

- **WAPE:** total absolute error / total actual orders (lower is better)
- **staff_exact:** share of store-hours where the forecast gives exactly the staff count actual demand needed
- **understaff/overstaff_hours:** staff-hours short of / above what actual demand needed

**Result:** LightGBM's error is **{vs_last:.1%} lower** than same-as-last-week and **{vs_avg:.1%} lower**
than a 4-week average.

## WAPE by week

{weekly_lgbm.to_markdown()}

## Notes

Hourly patterns in this dataset shift sharply from day to day (some days have no morning sales, then a
late surge), which caps how accurate any hourly model can be. At the daily level errors are much lower:
daily WAPE is {daily_wape["lightgbm"]:.1%} for LightGBM vs {daily_wape["same_as_last_week"]:.1%} for same-as-last-week.
"""
    )
    print(f"Report written to {REPORT}")


if __name__ == "__main__":
    main()
