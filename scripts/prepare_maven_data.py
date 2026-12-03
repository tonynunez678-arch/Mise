"""Turn the raw Maven Analytics "Coffee Shop Sales" transactions into hourly totals.

Usage:
    python scripts/prepare_maven_data.py path/to/coffee_shop_sales.csv

Accepts the CSV (comma- or pipe-delimited) or the original .xlsx. Writes
data/hourly_orders.csv with one row per store per open hour:

    store, timestamp, orders, items, revenue

Hours with no transactions inside a store's usual opening hours are filled with 0,
so the forecast sees quiet hours rather than missing ones.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "data" / "hourly_orders.csv"


def load_raw(path: Path) -> pd.DataFrame:
    if path.suffix.lower() in (".xlsx", ".xls"):
        df = pd.read_excel(path)
    else:
        with open(path, encoding="utf-8") as f:
            header = f.readline()
        sep = "|" if header.count("|") > header.count(",") else ","
        df = pd.read_csv(path, sep=sep)
    df.columns = [c.strip().lower() for c in df.columns]
    df["timestamp"] = pd.to_datetime(
        df["transaction_date"].astype(str) + " " + df["transaction_time"].astype(str)
    )
    return df


def to_hourly(df: pd.DataFrame, min_share_open: float = 0.5) -> pd.DataFrame:
    df = df.assign(
        hour_ts=df["timestamp"].dt.floor("h"),
        revenue=df["transaction_qty"] * df["unit_price"],
    )
    hourly = (
        df.groupby(["store_location", "hour_ts"])
        .agg(orders=("transaction_id", "count"), items=("transaction_qty", "sum"), revenue=("revenue", "sum"))
        .reset_index()
        .rename(columns={"store_location": "store", "hour_ts": "timestamp"})
    )

    frames = []
    days = pd.date_range(df["timestamp"].min().normalize(), df["timestamp"].max().normalize(), freq="D")
    for store, g in hourly.groupby("store"):
        # A store's opening hours = hours that have sales on at least half the days.
        share = g.groupby(g["timestamp"].dt.hour).size() / len(days)
        open_hours = sorted(share[share >= min_share_open].index)
        grid = pd.DataFrame(
            {"timestamp": [d + pd.Timedelta(hours=h) for d in days for h in open_hours]}
        )
        full = grid.merge(g.drop(columns="store"), on="timestamp", how="left").fillna(0)
        full.insert(0, "store", store)
        frames.append(full)

    out = pd.concat(frames, ignore_index=True)
    out["orders"] = out["orders"].astype(int)
    out["items"] = out["items"].astype(int)
    out["revenue"] = out["revenue"].round(2)
    return out.sort_values(["store", "timestamp"]).reset_index(drop=True)


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    hourly = to_hourly(load_raw(Path(sys.argv[1])))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    hourly.to_csv(OUT, index=False)
    print(f"Wrote {len(hourly):,} rows to {OUT}")
    print(hourly.groupby("store")["timestamp"].agg(["min", "max", "count"]))


if __name__ == "__main__":
    main()
