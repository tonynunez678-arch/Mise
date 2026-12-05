# Forecast backtest

_Generated 2026-12-05 by `python -m mise.forecast --weeks 8`_

**Data:** Maven Analytics Coffee Shop Sales: 7,240 store-hours, 148,388 orders,
Jan 01 2023 to Jun 30 2023. Stores: Astoria, Hell's Kitchen, Lower Manhattan.

**Setup:** rolling weekly backtest over the last 8 full weeks. For each week, every model is
trained only on data before that Monday and forecasts all 7 days hour by hour (one-week-ahead).
Weather features: on.
Staffing converts orders to people at 1 per 20 orders/hour (minimum 1).

## Overall

| model             |    mae |   wape |   staff_exact |   understaff_hours |   overstaff_hours |
|:------------------|-------:|-------:|--------------:|-------------------:|------------------:|
| four_week_average | 12.269 |  0.437 |         0.454 |                859 |               552 |
| lightgbm          | 10.607 |  0.378 |         0.495 |                725 |               530 |
| lightgbm_weather  | 10.662 |  0.38  |         0.504 |                699 |               536 |
| same_as_last_week | 14.671 |  0.522 |         0.414 |                857 |               733 |

- **WAPE:** total absolute error / total actual orders (lower is better)
- **staff_exact:** share of store-hours where the forecast gives exactly the staff count actual demand needed
- **understaff/overstaff_hours:** staff-hours short of / above what actual demand needed

**Result:** LightGBM's error is **27.7% lower** than same-as-last-week and **13.5% lower**
than a 4-week average.


## Weather

Features: temperature, precipitation, a rain flag (>= 0.5 mm/hour) and how far the temperature is from
its trailing 7-day average. Source: Open-Meteo historical archive for New York City.

**Adding weather makes LightGBM's error 0.5% higher (37.8% -> 38.0% WAPE; daily 13.4% -> 13.0%).**

Why so small: In this dataset, rainy hours have a median -3.5% change in orders vs. the same hour a week earlier, compared with dry hours, and daily rainfall barely correlates with daily orders (r = -0.00). There is little weather signal for a model to learn here; real cafes usually react more to rain and temperature.

The backtest feeds the model the weather that actually happened, which is the same as a perfect weather
forecast. That makes this a best case: in production the features would come from Open-Meteo's 7-day
forecast, which is less accurate further out.

## WAPE by week

| week       |   four_week_average |   lightgbm |   lightgbm_weather |   same_as_last_week |
|:-----------|--------------------:|-----------:|-------------------:|--------------------:|
| 2023-05-01 |               0.606 |      0.555 |              0.523 |               0.558 |
| 2023-05-08 |               0.438 |      0.486 |              0.474 |               0.742 |
| 2023-05-15 |               0.409 |      0.287 |              0.295 |               0.344 |
| 2023-05-22 |               0.298 |      0.289 |              0.288 |               0.467 |
| 2023-05-29 |               0.53  |      0.436 |              0.461 |               0.528 |
| 2023-06-05 |               0.49  |      0.425 |              0.433 |               0.689 |
| 2023-06-12 |               0.426 |      0.309 |              0.321 |               0.483 |
| 2023-06-19 |               0.32  |      0.266 |              0.268 |               0.385 |

## Notes

Hourly patterns in this dataset shift sharply from day to day (some days have no morning sales, then a
late surge), which caps how accurate any hourly model can be. At the daily level errors are much lower:
daily WAPE is 13.4% for LightGBM vs 14.8% for same-as-last-week.
