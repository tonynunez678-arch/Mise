# Mise

**Everything in its place. Everyone on time.**

Mise (pronounced "MEEZ", from *mise en place*) is a staff scheduling optimizer for cafes. It forecasts how busy each hour will be from past sales, then builds a weekly schedule that covers that demand while respecting staff availability, skills, labor rules and the budget. Managers can drag shifts around and see rule violations immediately.

![Mise week view: calendar of shifts, coverage vs. forecast grid, schedule summary and explanations](docs/screenshot.png)

## Results

Measured on real sales data: 148k orders from 3 NYC coffee shops, Jan–Jun 2023 ([data](data/README.md)).

**Forecast** ([full report](reports/forecast_backtest.md)): 8-week rolling backtest, each week forecast one week ahead using only earlier data.

| Model | Hourly error (WAPE) |
|---|---|
| Same as last week (baseline) | 52.2% |
| 4-week average (baseline) | 43.7% |
| **LightGBM (Mise)** | **37.8%**, i.e. **27.7% lower** than same-as-last-week and 13.5% lower than the 4-week average |

**Staffing** ([full report](reports/staffing_simulation.md)): for 24 store-weeks, the same solver, staff and rules built three schedules. Each was then scored against the staff actually needed.

| Plans for | Short staff-hours | Extra staff-hours | Total mismatch |
|---|---|---|---|
| Copy last week | 759 | 868 | 1,627 |
| Fixed template (same every day) | 803 | 523 | 1,326 |
| **Mise forecast** | **667** | 601 | **1,268** |

- Compared with copying last week, Mise cut overstaffing by **31%**, understaffing by **12%** and total mismatch by **22%**.
- Compared with a fixed template, Mise had **17% fewer short-staffed hours** for 5% more labor cost. The template is cheaper because it understaffs.
- Every weekly schedule solved to a proven optimum, with a **median solve time of 0.23s** (72 of 72 optimal).

Staff profiles are generated, so dollar amounts are illustrative. The comparison between strategies is the point.

## How it works

```
sales history ──► LightGBM forecast ──► staff needed per hour ──► CP-SAT solver ──► weekly schedule
 (hourly orders,    (orders/hr, one       (1 person per 20         (hard rules +        (calendar UI,
  holidays)          week ahead)           orders/hr)               weighted goals)      rule checks)
```

### Forecasting ([`backend/mise/forecast`](backend/mise/forecast))
- Features: hour, weekday, US holidays, store, and the same hour 1–4 weeks earlier.
- The model predicts orders **relative to the store's recent level**. Tree models can't extrapolate a growing trend, and the shops grew ~2x from January to June.
- Converts orders into staff needed, e.g. 1 person per 20 orders/hour.
- Optional weather features from the Open-Meteo archive API (`python -m mise.forecast.weather`).

### Schedule builder ([`backend/mise/solver.py`](backend/mise/solver.py))
Google OR-Tools **CP-SAT**. Every possible shift (day × start × length) becomes a yes/no decision per person.

| Hard rules (always hold) | Soft goals (weighted, minimised together) |
|---|---|
| Only work inside availability | Understaffing vs. forecast (heaviest) |
| One shift per day, 4–8 hours | Overstaffing vs. forecast |
| Weekly hours ≤ each person's max | Labor cost, and going over the budget |
| ≥10h rest between consecutive days | Shifts outside preferred times |
| A trained barista every open hour | Unfair spread of weekend/closing shifts |
| Unpaid 30-min break on shifts over 6h | Changes to the existing schedule when re-solving |

- **Sick calls:** re-solving with the current schedule as `previous` fills the gap while changing as few other shifts as possible.
- **Explanations:** each schedule includes plain-English reasons, e.g. "3 on shift Wed 8am–11am: forecast up to 48 orders/hr = 3 staff".
- **Infeasible weeks:** if the hard rules can't all hold, the solver says so (e.g. "No barista is available Sun at 7:00") instead of breaking them.

### Rule checker ([`backend/mise/evaluate.py`](backend/mise/evaluate.py))
This checks any schedule against the rules, including the solver's output and hand edits. It reports cost, coverage, labor as a % of forecast sales, and every violation.

### Web app ([`frontend`](frontend))
React + TypeScript + FullCalendar.
- Drag or resize shifts. Each edit is re-checked by the API, and shifts that break a rule turn red.
- Coverage grid of scheduled vs. needed staff for every hour.
- Click a shift to **call in sick and re-solve**, or remove it. **Undo edits** returns to the solver's schedule.

## Quick start

**Docker (everything in one container):**
```bash
docker compose up --build        # http://localhost:8000
```

**Local development:**
```bash
# API
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
uvicorn mise.api:app --reload    # http://localhost:8000/docs

# Web app (second terminal)
cd frontend
npm install
npm run dev                      # http://localhost:5173 (proxies /api to :8000)
```

**Command line:**
```bash
cd backend
python -m mise              # solve a generated cafe's week and print it
python -m mise.forecast     # forecast backtest -> reports/forecast_backtest.md
python -m mise.simulate     # staffing simulation -> reports/staffing_simulation.md (~30s)
pytest                      # 22 tests
```

## API

| Method | Path | Description |
|---|---|---|
| GET | `/api/stores` | Stores in the dataset with opening hours |
| GET | `/api/forecast/{store}` | Hourly orders, sales and staff needed for a week (`?week_start=YYYY-MM-DD`, a Monday) |
| GET | `/api/demo/request` | A ready-to-solve request: forecast demand for `?store=` plus generated staff |
| POST | `/api/schedule` | Build the best schedule (include `previous` to re-solve with minimal changes) |
| POST | `/api/evaluate` | Check a hand-edited schedule: violations, cost, coverage |

Interactive docs are at `/docs` when the server is running.

## Project structure
```
backend/mise/
  models.py         Pydantic models: Staff, Rules, Shift, ScheduleRequest/Result
  solver.py         CP-SAT schedule builder
  evaluate.py       rule checker, cost and coverage
  explain.py        plain-English explanations
  forecast/         features, LightGBM + baselines, backtest, weekly forecast, weather
  pipeline.py       forecast -> solver request
  simulate.py       staffing simulation
  api.py            FastAPI app (also serves the built frontend)
backend/tests/      rule checks, forecast leakage checks, re-solve, API
frontend/src/       React app
data/               hourly sales totals (from the Maven Analytics Coffee Shop Sales dataset)
reports/            generated backtest and simulation reports
scripts/            rebuild data/hourly_orders.csv from the raw transactions
```

## Roadmap
- [x] Hourly demand forecast with LightGBM, beating same-as-last-week and 4-week-average baselines
- [x] CP-SAT schedule builder with hard rules and weighted soft goals
- [x] Preferences, fair weekend/closing spread, labor budget, explanations
- [x] Sick-call re-solve with minimal changes
- [x] React calendar with drag-and-drop and live rule checks
- [x] Staffing simulation, Docker, CI
- [ ] Weather features evaluated in the backtest (code is ready; needs Open-Meteo access)
- [ ] Postgres persistence for staff, availability and saved schedules
- [ ] Staff-facing availability and shift-swap requests
- [ ] "Kaizen loop": weekly retrain and forecast-vs-actual tracking
- [ ] SMS notifications

## Tech
Python · FastAPI · Pydantic · Google OR-Tools (CP-SAT) · LightGBM · pandas · pytest · React · TypeScript · FullCalendar · Vite · Docker · GitHub Actions

## Data credit
Sales data: *Coffee Shop Sales* sample dataset by Maven Analytics.
