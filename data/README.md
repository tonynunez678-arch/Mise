# Data

`hourly_orders.csv`: hourly order counts, items and revenue per store, built from the
**Coffee Shop Sales** dataset by Maven Analytics (149k transactions from three New York City
coffee shops, Jan–Jun 2023; free sample data from the Maven Analytics Data Playground,
also mirrored on Kaggle).

Only these hourly totals are committed, not the raw transactions. To rebuild from the raw file:

```bash
python scripts/prepare_maven_data.py "Coffee Shop Sales.xlsx"   # .xlsx or .csv
```

Columns: `store, timestamp, orders, items, revenue`. Hours inside a store's usual opening
hours with no sales are filled with 0. A few hundred transactions in rarely-open hours
(e.g. after 8pm) are dropped.

`weather_hourly.csv` (optional, not committed): created by `python -m mise.forecast.weather`.
