"""Optional weather features from the Open-Meteo archive API (free, no key).

    python -m mise.forecast.weather 2023-01-01 2023-07-09

writes data/weather_hourly.csv (NYC by default). Once that file exists, run the
backtest with --weather to include temperature and precipitation as features.
Needs network access to archive-api.open-meteo.com.
"""

from __future__ import annotations

import json
import sys
import urllib.parse
import urllib.request

import pandas as pd

from .data import WEATHER_CSV

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
NYC = (40.7128, -74.0060)


def parse_open_meteo(payload: dict) -> pd.DataFrame:
    hourly = payload["hourly"]
    return pd.DataFrame(
        {
            "timestamp": pd.to_datetime(hourly["time"]),
            "temperature_2m": hourly["temperature_2m"],
            "precipitation": hourly["precipitation"],
        }
    )


def fetch_weather(start: str, end: str, lat: float = NYC[0], lon: float = NYC[1]) -> pd.DataFrame:
    query = urllib.parse.urlencode(
        {
            "latitude": lat,
            "longitude": lon,
            "start_date": start,
            "end_date": end,
            "hourly": "temperature_2m,precipitation",
            "timezone": "America/New_York",
        }
    )
    with urllib.request.urlopen(f"{ARCHIVE_URL}?{query}", timeout=30) as resp:
        return parse_open_meteo(json.load(resp))


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    df = fetch_weather(sys.argv[1], sys.argv[2])
    WEATHER_CSV.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(WEATHER_CSV, index=False)
    print(f"Wrote {len(df):,} hours of weather to {WEATHER_CSV}")


if __name__ == "__main__":
    main()
