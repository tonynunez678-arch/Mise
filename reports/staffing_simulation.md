# Staffing simulation

_Generated 2026-12-05 by `python -m mise.simulate --weeks 8`_

**Question:** if a manager had scheduled each of the last 8 weeks at all 3 stores, how close
would the schedule have come to the staff actually needed?

**Setup:** for every store-week, three schedules are built with the same CP-SAT solver, the same
12 generated staff and the same hard rules. Only the demand they plan for differs:

| Strategy | Plans for |
|---|---|
| fixed_template | a hand-built-style template: the same every day, staffed for the average hour-of-day demand of the previous 4 weeks |
| copy_last_week | exactly what last week needed |
| mise_forecast | the one-week-ahead LightGBM forecast (trained only on earlier data) |

Each schedule's hourly headcount is compared with the staff actually needed, from real orders
at 1 person per 20 orders/hour (minimum 1). Staff are generated, so absolute
costs are illustrative; the comparison between strategies is the point.

## Totals (24 store-weeks)

| strategy       |   understaff_hours |   overstaff_hours |   staff_hours |   labor_cost |   mismatch_hours |
|:---------------|-------------------:|------------------:|--------------:|-------------:|-----------------:|
| fixed_template |                803 |               523 |          3844 |        69842 |             1326 |
| copy_last_week |                766 |               875 |          4245 |        77504 |             1641 |
| mise_forecast  |                665 |               599 |          4058 |        74014 |             1264 |

## Results

- Overstaffing: Mise 599h vs fixed template 523h (14.5% more) and copy-last-week 875h (31.5% fewer)
- Understaffing: Mise 665h vs fixed template 803h (17.2% fewer) and copy-last-week 766h (13.2% fewer)
- Total mismatch (under + over): Mise 1264h vs fixed template 1326h (4.7% fewer) and copy-last-week 1641h (23.0% fewer)
- Labor cost: Mise $74,014 vs fixed template $69,842 and copy-last-week $77,504
- Solve time per weekly schedule: median 0.32s, max 1.55s (72 solves; statuses {'OPTIMAL': 72})

## Caveats

- Staff profiles are generated, not from a real cafe.
- The "1 person per 20 orders/hour" conversion is an assumption; change it with `--orders-per-staff`.
- Hard rules (e.g. 4-hour minimum shifts, a barista every hour) force some overstaffing in every
  strategy, so no schedule reaches zero.
- Every solve reaches a proven optimum, but when several schedules tie on the objective the
  multi-threaded solver may pick a different one between runs, so totals can move by ~1% per run.
