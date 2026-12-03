# Staffing simulation

_Generated 2026-12-03 by `python -m mise.simulate --weeks 8`_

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
| fixed_template |                803 |               523 |          3843 |        68426 |             1326 |
| copy_last_week |                759 |               868 |          4244 |        75856 |             1627 |
| mise_forecast  |                667 |               601 |          4058 |        72146 |             1268 |

## Results

- Overstaffing: Mise 601h vs fixed template 523h (14.9% more) and copy-last-week 868h (30.8% fewer)
- Understaffing: Mise 667h vs fixed template 803h (16.9% fewer) and copy-last-week 759h (12.1% fewer)
- Total mismatch (under + over): Mise 1268h vs fixed template 1326h (4.4% fewer) and copy-last-week 1627h (22.1% fewer)
- Labor cost: Mise $72,146 vs fixed template $68,426 and copy-last-week $75,856
- Solve time per weekly schedule: median 0.23s, max 0.64s (72 solves; statuses {'OPTIMAL': 72})

## Caveats

- Staff profiles are generated, not from a real cafe.
- The "1 person per 20 orders/hour" conversion is an assumption; change it with `--orders-per-staff`.
- Hard rules (e.g. 4-hour minimum shifts, a barista every hour) force some overstaffing in every
  strategy, so no schedule reaches zero.
- Every solve reaches a proven optimum, but when several schedules tie on the objective the
  multi-threaded solver may pick a different one between runs, so totals can move by ~1% per run.
