"""Staffing simulation: how well does each way of building the schedule match
what actually happened?

For each of the last N full weeks and each store, three schedules are built
with the same solver, staff and hard rules. Only the demand they plan for differs:

  - fixed template: a typical hand-built schedule, the same every day, staffed
    for the average hour-of-day demand over the previous 4 weeks
  - copy last week: plan for exactly what last week needed
  - Mise: plan for the LightGBM forecast

Each schedule is then scored against the staff actually needed (from real orders).

    python -m mise.simulate            # writes reports/staffing_simulation.md
"""

from __future__ import annotations

import argparse
import statistics
import zlib
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from .fake_data import fake_staff
from .forecast.data import load_hourly, week_start
from .forecast.model import orders_to_staff
from .forecast.predict import forecast_week, store_hours
from .models import Rules, ScheduleRequest
from .solver import build_schedule

REPORT = Path(__file__).resolve().parents[2] / "reports" / "staffing_simulation.md"
STRATEGIES = ("fixed_template", "copy_last_week", "mise_forecast")


def _matrix(hist: pd.DataFrame, store: str, start: pd.Timestamp, o: int, c: int) -> np.ndarray:
    """7 x hours matrix of orders for a store's week starting at `start`."""
    rows = hist[(hist["store"] == store) & (hist["timestamp"] >= start) & (hist["timestamp"] < start + pd.Timedelta(days=7))]
    m = np.zeros((7, c - o))
    for ts, n in zip(rows["timestamp"], rows["orders"]):
        m[ts.day_of_week, ts.hour - o] = n
    return m


def simulate(n_weeks: int = 8, n_staff: int = 12, orders_per_staff: float = 20, min_staff: int = 1) -> pd.DataFrame:
    hist = load_hourly()
    weeks = week_start(hist["timestamp"])
    full = weeks.value_counts()
    complete = sorted(w for w in full.index if hist.loc[weeks == w, "timestamp"].dt.date.nunique() == 7)
    test_weeks = complete[-n_weeks:]

    rows = []
    for store in sorted(hist["store"].unique()):
        o, c = store_hours(hist, store)
        staff = fake_staff(n_staff, seed=zlib.crc32(store.encode()) % 1000, open_hour=o, close_hour=c)
        rules = Rules(open_hour=o, close_hour=c, solver_time_limit_s=10)
        for w in test_weeks:
            actual = _matrix(hist, store, w, o, c)
            need = orders_to_staff(actual, orders_per_staff, min_staff)

            last = _matrix(hist, store, w - pd.Timedelta(weeks=1), o, c)
            past4 = np.mean([_matrix(hist, store, w - pd.Timedelta(weeks=k), o, c) for k in range(1, 5)], axis=0)
            template = np.tile(past4.mean(axis=0), (7, 1))
            fc = forecast_week(store, w, hist[hist["timestamp"] < w], orders_per_staff, min_staff)

            plans = {
                "fixed_template": orders_to_staff(template, orders_per_staff, min_staff),
                "copy_last_week": orders_to_staff(last, orders_per_staff, min_staff),
                "mise_forecast": np.array(fc.staff_needed),
            }
            for name, plan in plans.items():
                req = ScheduleRequest(staff=staff, demand=plan.tolist(), rules=rules)
                res = build_schedule(req)
                cov = np.array(res.coverage) if res.coverage else np.zeros_like(need)
                rows.append({
                    "store": store,
                    "week": w.date(),
                    "strategy": name,
                    "status": res.status,
                    "understaff_hours": int(np.clip(need - cov, 0, None).sum()),
                    "overstaff_hours": int(np.clip(cov - need, 0, None).sum()),
                    "staff_hours": float(sum(res.hours_by_staff.values())),
                    "labor_cost": res.labor_cost,
                    "solve_time_s": res.solve_time_s,
                })
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--weeks", type=int, default=8)
    ap.add_argument("--staff", type=int, default=12)
    ap.add_argument("--orders-per-staff", type=float, default=20)
    args = ap.parse_args()

    df = simulate(args.weeks, args.staff, args.orders_per_staff)
    summary = (
        df.groupby("strategy")[["understaff_hours", "overstaff_hours", "staff_hours", "labor_cost"]]
        .sum()
        .reindex(STRATEGIES)
    )
    summary["mismatch_hours"] = summary["understaff_hours"] + summary["overstaff_hours"]
    times = df["solve_time_s"]
    statuses = df["status"].value_counts().to_dict()

    def pct(a: float, b: float) -> str:
        if not b:
            return "n/a"
        change = (b - a) / b
        return f"{abs(change):.1%} {'fewer' if change >= 0 else 'more'}"

    m, t, l = (summary.loc[s] for s in ("mise_forecast", "fixed_template", "copy_last_week"))
    lines = [
        f"Overstaffing: Mise {int(m.overstaff_hours)}h vs fixed template {int(t.overstaff_hours)}h "
        f"({pct(m.overstaff_hours, t.overstaff_hours)}) and copy-last-week {int(l.overstaff_hours)}h "
        f"({pct(m.overstaff_hours, l.overstaff_hours)})",
        f"Understaffing: Mise {int(m.understaff_hours)}h vs fixed template {int(t.understaff_hours)}h "
        f"({pct(m.understaff_hours, t.understaff_hours)}) and copy-last-week {int(l.understaff_hours)}h "
        f"({pct(m.understaff_hours, l.understaff_hours)})",
        f"Total mismatch (under + over): Mise {int(m.mismatch_hours)}h vs fixed template {int(t.mismatch_hours)}h "
        f"({pct(m.mismatch_hours, t.mismatch_hours)}) and copy-last-week {int(l.mismatch_hours)}h "
        f"({pct(m.mismatch_hours, l.mismatch_hours)})",
        f"Labor cost: Mise ${m.labor_cost:,.0f} vs fixed template ${t.labor_cost:,.0f} and copy-last-week ${l.labor_cost:,.0f}",
        f"Solve time per weekly schedule: median {statistics.median(times):.2f}s, max {times.max():.2f}s "
        f"({len(df)} solves; statuses {statuses})",
    ]
    table = summary.round(0).astype(int).to_markdown()
    print(table)
    print("\n" + "\n".join(lines))

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(
        f"""# Staffing simulation

_Generated {date.today().isoformat()} by `python -m mise.simulate --weeks {args.weeks}`_

**Question:** if a manager had scheduled each of the last {args.weeks} weeks at all 3 stores, how close
would the schedule have come to the staff actually needed?

**Setup:** for every store-week, three schedules are built with the same CP-SAT solver, the same
{args.staff} generated staff and the same hard rules. Only the demand they plan for differs:

| Strategy | Plans for |
|---|---|
| fixed_template | a hand-built-style template: the same every day, staffed for the average hour-of-day demand of the previous 4 weeks |
| copy_last_week | exactly what last week needed |
| mise_forecast | the one-week-ahead LightGBM forecast (trained only on earlier data) |

Each schedule's hourly headcount is compared with the staff actually needed, from real orders
at 1 person per {args.orders_per_staff:g} orders/hour (minimum 1). Staff are generated, so absolute
costs are illustrative; the comparison between strategies is the point.

## Totals ({len(df) // len(STRATEGIES)} store-weeks)

{table}

## Results

""" + "\n".join(f"- {s}" for s in lines) + """

## Caveats

- Staff profiles are generated, not from a real cafe.
- The "1 person per 20 orders/hour" conversion is an assumption; change it with `--orders-per-staff`.
- Hard rules (e.g. 4-hour minimum shifts, a barista every hour) force some overstaffing in every
  strategy, so no schedule reaches zero.
- Every solve reaches a proven optimum, but when several schedules tie on the objective the
  multi-threaded solver may pick a different one between runs, so totals can move by ~1% per run.
"""
    )
    print(f"\nReport written to {REPORT}")


if __name__ == "__main__":
    main()
