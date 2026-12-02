# Mise

**Everything in its place. Everyone on time.**

Mise (pronounced "MEEZ", from *mise en place*) is a staff scheduling optimizer for cafes. It predicts how busy each hour will be, then builds a weekly schedule that covers that demand while respecting staff availability, skills, labor rules and the budget.

> **Status: in progress.** The constraint-solving schedule builder works on generated cafe data. Demand forecasting and the calendar frontend come next. See [Roadmap](#roadmap).

## How it works

```
sales history ──► demand forecast ──► staff needed per hour ──► CP-SAT solver ──► weekly schedule
 (+ weather,        (LightGBM,          (e.g. 1 barista per       (hard rules +       (calendar UI,
   holidays)         planned)            25 orders/hr)             soft goals)          cost summary)
```

### Schedule builder (working)
Built on Google OR-Tools **CP-SAT**. Every possible shift (day × start × length) becomes a yes/no decision per staff member.

**Hard rules: always hold**
- Staff only work inside their availability
- At most one shift per person per day, 4–8 hours long
- Weekly hours ≤ each person's maximum
- At least 10 hours' rest between shifts on consecutive days
- At least one trained barista on every open hour
- Shifts over 6 hours include an unpaid 30-minute break

**Soft goals: minimised together, with weights**
- Understaffing compared with forecast demand (heavy penalty)
- Overstaffing compared with forecast demand
- Total labor cost

If the hard rules can't all be met (e.g. no barista is available on Sunday), the solver returns `INFEASIBLE` rather than a schedule that breaks them.

## Quick start

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

python -m mise            # solve a fake 10-person cafe week and print it
pytest                    # run the test suite
uvicorn mise.api:app --reload   # API at http://localhost:8000/docs
```

### API
| Method | Path | Description |
|---|---|---|
| GET | `/health` | Health check |
| GET | `/demo/request` | A generated cafe (staff + demand) ready to POST |
| POST | `/schedule` | Build a schedule from staff, demand and rules |

## Project structure
```
backend/
  mise/
    models.py      # Pydantic models: Staff, Rules, Shift, ScheduleRequest/Result
    solver.py      # CP-SAT schedule builder
    fake_data.py   # Generated staff and demand for development
    api.py         # FastAPI app
  tests/           # Hard-rule checks, infeasibility, API round trip
frontend/          # React + FullCalendar (planned)
docs/PROJECT.md    # Full project plan
```

## Roadmap
- [x] Domain models and validation
- [x] CP-SAT schedule builder with hard rules and weighted soft goals
- [x] FastAPI endpoints and tests, CI
- [ ] Hourly demand forecast from a Kaggle coffee-shop sales dataset (LightGBM vs. same-as-last-week baseline)
- [ ] Weather (Open-Meteo) and holiday features
- [ ] Postgres persistence for staff, availability and schedules
- [ ] Soft preferences: preferred shifts, fair weekend/closing distribution, fewer split shifts
- [ ] Plain-English explanations ("Added a 2nd barista Sat 8–11am: forecast 60 orders/hr")
- [ ] React calendar with drag-and-drop editing and live rule warnings
- [ ] Cost and coverage dashboard
- [ ] Stretch: re-scheduling after a sick call with minimal changes, shift swaps, SMS

## Tech
Python · FastAPI · Pydantic · Google OR-Tools (CP-SAT) · pytest · GitHub Actions. Planned: LightGBM, pandas, Postgres, React, FullCalendar, Docker.
