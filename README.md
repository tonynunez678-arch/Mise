# Mise

**Everything in its place. Everyone on time.**

Mise (pronounced "MEEZ", from *mise en place*) is a staff scheduling optimizer for cafes. It forecasts how busy each hour will be from past sales, then builds a weekly schedule that covers that demand while respecting staff availability, skills, labor rules and the budget. Managers drag shifts around and see rule violations immediately, then save and publish the week. Staff check their shifts on their phone, update their availability, and swap shifts with coworkers who can legally take them.

![Mise week view: calendar of shifts, coverage vs. forecast grid, schedule summary and explanations](docs/screenshot.png)

<img src="docs/screenshot-staff.png" alt="Staff view on a phone: my shifts, give-away buttons and open shifts" width="300">

## Results

Measured on real sales data: 148k orders from 3 NYC coffee shops, Jan–Jun 2023 ([data](data/README.md)).

**Forecast** ([full report](reports/forecast_backtest.md)): 8-week rolling backtest, each week forecast one week ahead using only earlier data.

| Model | Hourly error (WAPE) |
|---|---|
| Same as last week (baseline) | 52.2% |
| 4-week average (baseline) | 43.7% |
| **LightGBM (Mise)** | **37.8%**, i.e. **27.7% lower** than same-as-last-week and 13.5% lower than the 4-week average |
| LightGBM + weather | 38.0% (no gain here; see below) |

Adding weather (temperature, rain, unusually warm or cold days) **didn't improve hourly accuracy** on this dataset. It helped slightly per day (13.4% → 13.0% daily error). A direct check shows why: this sample data barely reacts to rain, with rainy hours only ~3.5% below the same hour the week before. Weather support stays in as an option, off by default.

**Staffing** ([full report](reports/staffing_simulation.md)): for 24 store-weeks, the same solver, staff and rules built three schedules. Each was then scored against the staff actually needed.

| Plans for | Short staff-hours | Extra staff-hours | Total mismatch |
|---|---|---|---|
| Copy last week | 766 | 875 | 1,641 |
| Fixed template (same every day) | 803 | 523 | 1,326 |
| **Mise forecast** | **665** | 599 | **1,264** |

- Compared with copying last week, Mise cut overstaffing by **31%**, understaffing by **13%** and total mismatch by **23%**.
- Compared with a fixed template, Mise had **17% fewer short-staffed hours** for 6% more labor cost. The template is cheaper because it understaffs.
- Every weekly schedule solved to a proven optimum, with a **median solve time of 0.32s** (72 of 72 optimal).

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
- Optional weather features from Open-Meteo's NYC history (`data/weather_hourly.csv`): temperature, rain, and how far the temperature is from its 7-day average. The backtest uses the weather that actually happened (a best case); in production you'd use Open-Meteo's 7-day forecast.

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

### Saved data ([`backend/mise/orm.py`](backend/mise/orm.py), [`repo.py`](backend/mise/repo.py))
Postgres via SQLAlchemy, with Alembic migrations (SQLite for quick local runs and tests).
- **Staff:** create, edit and remove team members. Removing someone keeps their past shifts readable.
- **Schedules:** save drafts and publish them. Publishing is refused if any hard rule is broken.
- The test suite runs against both SQLite and a real Postgres in CI.

### Shift swaps ([`backend/mise/swaps.py`](backend/mise/swaps.py))
- Staff give a shift to a specific coworker, or offer it to anyone. Mise only suggests coworkers who can take it **without breaking a hard rule** (availability, hours, rest, barista coverage).
- Coworkers can take open offers. The manager approves or declines. Approval re-checks every rule and updates the published schedule.
- If the manager has changed that shift in the meantime, approval fails cleanly instead of applying to the wrong shift.

### Web app ([`frontend`](frontend))
React + TypeScript + FullCalendar, with three tabs:
- **Schedule (manager):** pick any week, then drag or resize shifts; each edit is re-checked, with broken rules shown in red. Also: coverage grid, **call in sick and re-solve**, save/publish/open saved weeks, an optional weather-aware forecast, and the swap-request inbox.
- **Past weeks:** any of the 20 weeks from Feb 13 to Jun 26, 2023 can be scheduled, each forecast using only earlier data. For complete past weeks, the coverage grid can switch to **what actually happened**, showing how many staff-hours that schedule would have been short or over against real sales.
- **Team (manager):** add and edit staff, skills, wages, hour limits, and a click-and-drag weekly availability grid.
- **Store (manager):** add a new cafe that has no sales history. You set its hours and type how many staff it needs each hour of a typical week, with shortcuts such as "copy Monday to Tue–Fri". Mise then schedules real upcoming weeks for it with all the same rules. New stores can start with a sample team and can be deleted. The 3 dataset stores keep their forecast.
- **Staff view (phone-friendly):** my shifts, give a shift away, take open shifts, track my requests, and edit my availability. It's in demo mode: you pick a name instead of logging in.

## Quick start

**Docker (app + Postgres):**
```bash
docker compose up --build        # http://localhost:8000
```
The first start creates the database tables and loads the 3 stores with 12 generated staff each. Data persists between restarts (`docker compose down -v` wipes it).

**Local development:**
```bash
# API
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
uvicorn mise.api:app --reload    # http://localhost:8000/docs (uses SQLite at backend/mise.db)
# To use Postgres instead: DATABASE_URL=postgresql://user:pass@localhost:5432/mise

# Web app (second terminal)
cd frontend
npm install
npm run dev                      # http://localhost:5173 (proxies /api to :8000)
```

**Command line:**
```bash
cd backend
python -m mise              # solve a generated cafe's week and print it
python -m mise.forecast --weather   # forecast backtest -> reports/forecast_backtest.md
python -m mise.simulate     # staffing simulation -> reports/staffing_simulation.md (~30s)
pytest                      # 47 tests (set MISE_TEST_DATABASE_URL to run them on Postgres)
```

## API

| Method | Path | Description |
|---|---|---|
| GET | `/api/stores` | Stores with opening hours, team size and where their staffing comes from |
| POST | `/api/stores` | Add a store with hand-entered staffing (optional sample team) |
| PUT, DELETE | `/api/stores/{id}` | Edit a hand-staffed store's name, hours and staffing grid, or delete it |
| GET | `/api/stores/{id}/weeks` | Weeks that can be scheduled (and whether real sales exist to compare) |
| GET | `/api/stores/{id}/forecast` | Hourly orders, sales and staff needed for a week (`?week_start=` a Monday, `?weather=true`), plus actual sales for past weeks |
| GET | `/api/stores/{id}/request` | A ready-to-solve request: the store's team plus forecast demand |
| POST | `/api/schedule` | Build the best schedule (include `previous` to re-solve with minimal changes) |
| POST | `/api/evaluate` | Check a hand-edited schedule: violations, cost, coverage |
| GET, POST | `/api/stores/{id}/staff` | List or add team members |
| GET, PUT, DELETE | `/api/staff/{id}` | View, edit or remove a team member |
| GET, POST | `/api/stores/{id}/schedules`, `/api/schedules` | List or save schedules (draft or published) |
| GET, PUT, DELETE | `/api/schedules/{id}` | Open, update/publish or delete a saved schedule |
| GET | `/api/staff/{id}/shifts` | A person's shifts in the latest published schedule |
| PUT | `/api/staff/{id}/availability` | A person updates their own availability |
| GET | `/api/staff/{id}/swap-candidates` | Coworkers who could take a shift without breaking a rule |
| GET, POST | `/api/stores/{id}/swaps`, `/api/swaps` | List or create swap requests |
| POST | `/api/swaps/{id}/take` · `cancel` · `approve` · `decline` | Move a swap request along |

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
  db.py, orm.py     database connection and tables
  migrations/       Alembic migrations
  repo.py           stores, staff and saved schedules
  swaps.py          staff self-service and shift swaps
  api.py            FastAPI app (also serves the built frontend)
backend/tests/      rule checks, forecast leakage checks, re-solve, persistence, swaps, API
frontend/src/       React app (pages/: Schedule, Team, Store, Staff view)
data/               hourly sales totals (Maven Analytics) and NYC weather (Open-Meteo)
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
- [x] Postgres persistence for staff, availability and saved schedules
- [x] Staff view: my shifts, availability, rule-checked shift swaps with manager approval
- [x] Weather features evaluated in the backtest (no gain on this dataset)
- [x] Week picker with forecast-vs-actual comparison for past weeks
- [x] New stores with hand-entered staffing
- [ ] Demo GIF and live deployment
- [ ] Logins (manager vs. staff roles)
- [ ] "Kaizen loop": weekly retrain and forecast-vs-actual tracking
- [ ] SMS notifications

## Tech
Python · FastAPI · Pydantic · Google OR-Tools (CP-SAT) · LightGBM · pandas · PostgreSQL · SQLAlchemy · Alembic · pytest · React · TypeScript · FullCalendar · Vite · Docker Compose · GitHub Actions

## Data credit
Sales data: *Coffee Shop Sales* sample dataset by Maven Analytics. Weather: [Open-Meteo](https://open-meteo.com/) historical archive (CC BY 4.0).
