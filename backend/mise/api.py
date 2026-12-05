"""FastAPI app. Run with: uvicorn mise.api:app --reload"""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date, timedelta
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
import pandas as pd
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import repo, swaps
from .db import get_session, migrate, session_scope
from .evaluate import evaluate
from .explain import explain
from .fake_data import fake_request
from .forecast.data import load_weather
from .forecast.predict import available_weeks
from .models import ScheduleRequest, ScheduleResult, Shift, Window
from .pipeline import cached_forecast, history, stores as dataset_stores
from .solver import build_schedule


@asynccontextmanager
async def lifespan(_: FastAPI):
    migrate()
    with session_scope() as s:
        repo.seed_stores(s, dataset_stores())
    yield


app = FastAPI(title="Mise", description="Everything in its place. Everyone on time.", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
DB = Depends(get_session)


@app.exception_handler(repo.NotFound)
async def _not_found(_: Request, exc: repo.NotFound):
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(swaps.Conflict)
async def _conflict(_: Request, exc: swaps.Conflict):
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.exception_handler(repo.Invalid)
async def _invalid(_: Request, exc: repo.Invalid):
    return JSONResponse(
        status_code=422,
        content={"detail": str(exc), "violations": [v.model_dump() for v in exc.violations]},
    )


class ForecastOut(BaseModel):
    store: str
    week_start: str
    open_hour: int
    close_hour: int
    # None for stores whose staffing is entered by hand (no sales history to forecast from).
    orders: list[list[float]] | None
    revenue: list[list[float]] | None
    staff_needed: list[list[int]]
    actual_orders: list[list[float]] | None = None
    actual_staff_needed: list[list[int]] | None = None


class WeekOut(BaseModel):
    week_start: date
    has_actuals: bool  # the whole week is in the sales data, so it can be compared


class EvaluateIn(BaseModel):
    request: ScheduleRequest
    shifts: list[Shift]


def _forecast(store_name: str, week_start: date | None, orders_per_staff: float = 20, weather: bool = False):
    if weather and load_weather() is None:
        raise HTTPException(status_code=400, detail="no weather data (data/weather_hourly.csv)")
    try:
        return cached_forecast(store_name, week_start.isoformat() if week_start else None, orders_per_staff, 1, weather)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


# ---------- health & stores ----------

@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/stores", response_model=list[repo.StoreOut])
def list_stores(db: Session = DB):
    return repo.list_stores(db)


@app.post("/api/stores", response_model=repo.StoreOut, status_code=201)
def create_store(data: repo.StoreIn, db: Session = DB):
    """Add a store without sales history; its staffing per hour is entered by hand."""
    return repo.create_store(db, data)


@app.put("/api/stores/{store_id}", response_model=repo.StoreOut)
def update_store(store_id: int, data: repo.StoreUpdate, db: Session = DB):
    return repo.update_store(db, store_id, data)


@app.delete("/api/stores/{store_id}", status_code=204)
def delete_store(store_id: int, db: Session = DB):
    repo.delete_store(db, store_id)


def _this_monday() -> date:
    today = date.today()
    return today - timedelta(days=today.weekday())


def _manual_week(week_start: date | None) -> date:
    """Default for hand-staffed stores: next week, the one a manager is planning."""
    week = week_start or _this_monday() + timedelta(weeks=1)
    if week.weekday() != 0:
        raise HTTPException(status_code=400, detail="week must start on a Monday")
    return week


@app.get("/api/stores/{store_id}/weeks", response_model=list[WeekOut])
def weeks(store_id: int, db: Session = DB):
    """Weeks that can be forecast and scheduled, oldest first."""
    store = repo.get_store(db, store_id)
    if store.demand_mode == "manual":
        this_monday = _this_monday()
        return [WeekOut(week_start=this_monday + timedelta(weeks=i), has_actuals=False) for i in range(8)]
    h = history()
    h = h[h["store"] == store.name]
    days = set(h["timestamp"].dt.normalize())
    out = []
    for w in available_weeks(h):
        full = all(w + pd.Timedelta(days=d) in days for d in range(7))
        out.append(WeekOut(week_start=w.date(), has_actuals=full))
    return out


@app.get("/api/stores/{store_id}/forecast", response_model=ForecastOut)
def forecast(store_id: int, week_start: date | None = None, orders_per_staff: float = 20, weather: bool = False,
             db: Session = DB):
    """Hourly orders, sales and staff needed for a Monday-Sunday week (`weather=true` adds weather features)."""
    store = repo.get_store(db, store_id)
    if store.demand_mode == "manual":
        return ForecastOut(store=store.name, week_start=_manual_week(week_start).isoformat(),
                           open_hour=store.open_hour, close_hour=store.close_hour,
                           orders=None, revenue=None, staff_needed=store.manual_demand)
    fc = _forecast(store.name, week_start, orders_per_staff, weather)
    return ForecastOut(**{**fc.__dict__, "week_start": fc.week_start.date().isoformat()})


@app.get("/api/stores/{store_id}/request", response_model=ScheduleRequest)
def store_request(store_id: int, week_start: date | None = None, orders_per_staff: float = 20, weather: bool = False,
                  db: Session = DB):
    """A ready-to-solve request: this store's team plus forecast (or hand-entered) demand for the week."""
    store = repo.get_store(db, store_id)
    if store.demand_mode == "manual":
        _manual_week(week_start)
        return repo.schedule_request(db, store_id, demand=store.manual_demand)
    fc = _forecast(store.name, week_start, orders_per_staff, weather)
    return repo.schedule_request(
        db, store_id, demand=fc.staff_needed, forecast_orders=fc.orders, forecast_revenue=fc.revenue
    )


# ---------- staff ----------

@app.get("/api/stores/{store_id}/staff", response_model=list[repo.StaffOut])
def list_staff(store_id: int, include_inactive: bool = False, db: Session = DB):
    return repo.list_staff(db, store_id, include_inactive)


@app.post("/api/stores/{store_id}/staff", response_model=repo.StaffOut, status_code=201)
def create_staff(store_id: int, data: repo.StaffIn, db: Session = DB):
    return repo.create_staff(db, store_id, data)


@app.get("/api/staff/{staff_id}", response_model=repo.StaffOut)
def get_staff(staff_id: str, db: Session = DB):
    return repo.get_staff(db, staff_id)


@app.put("/api/staff/{staff_id}", response_model=repo.StaffOut)
def update_staff(staff_id: str, data: repo.StaffIn, db: Session = DB):
    return repo.update_staff(db, staff_id, data)


@app.delete("/api/staff/{staff_id}", status_code=204)
def delete_staff(staff_id: str, db: Session = DB):
    repo.deactivate_staff(db, staff_id)


# ---------- solving ----------

@app.get("/api/demo/request", response_model=ScheduleRequest)
def demo_request(n_staff: int = 10, seed: int = 0) -> ScheduleRequest:
    """A generated cafe (no database) you can POST straight to /api/schedule."""
    return fake_request(n_staff, seed)


@app.post("/api/schedule", response_model=ScheduleResult)
def schedule(req: ScheduleRequest) -> ScheduleResult:
    """Build the best schedule for this request (include `previous` to re-solve with minimal changes)."""
    return build_schedule(req)


@app.post("/api/evaluate", response_model=ScheduleResult)
def evaluate_schedule(body: EvaluateIn) -> ScheduleResult:
    """Check a hand-edited schedule: rule violations, cost and coverage."""
    result = evaluate(body.request, body.shifts)
    result.explanations = explain(body.request, result)
    return result


# ---------- saved schedules ----------

@app.get("/api/stores/{store_id}/schedules", response_model=list[repo.ScheduleSummary])
def list_schedules(store_id: int, db: Session = DB):
    return repo.list_schedules(db, store_id)


@app.post("/api/schedules", response_model=repo.ScheduleOut, status_code=201)
def create_schedule(data: repo.ScheduleIn, db: Session = DB):
    return repo.create_schedule(db, data)


@app.get("/api/schedules/{schedule_id}", response_model=repo.ScheduleOut)
def get_schedule(schedule_id: int, db: Session = DB):
    return repo.get_schedule(db, schedule_id)


@app.put("/api/schedules/{schedule_id}", response_model=repo.ScheduleOut)
def update_schedule(schedule_id: int, data: repo.ScheduleUpdate, db: Session = DB):
    return repo.update_schedule(db, schedule_id, data)


@app.delete("/api/schedules/{schedule_id}", status_code=204)
def delete_schedule(schedule_id: int, db: Session = DB):
    repo.delete_schedule(db, schedule_id)


# ---------- staff self-service & swaps ----------

class AvailabilityIn(BaseModel):
    availability: list[Window]
    preferred: list[Window] = []


@app.get("/api/staff/{staff_id}/shifts", response_model=swaps.MyShifts)
def my_shifts(staff_id: str, db: Session = DB):
    """This person's shifts in their store's latest published schedule."""
    return swaps.my_shifts(db, staff_id)


@app.put("/api/staff/{staff_id}/availability", response_model=repo.StaffOut)
def set_availability(staff_id: str, data: AvailabilityIn, db: Session = DB):
    return repo.set_availability(db, staff_id, data.availability, data.preferred)


@app.get("/api/staff/{staff_id}/swap-candidates", response_model=list[swaps.Candidate])
def swap_candidates(staff_id: str, day: int, start: int, end: int, db: Session = DB):
    """Coworkers who could take this shift without breaking a hard rule."""
    return swaps.candidates(db, staff_id, day, start, end)


@app.get("/api/stores/{store_id}/swaps", response_model=list[swaps.SwapOut])
def list_swaps(store_id: int, status: str | None = None, staff_id: str | None = None, db: Session = DB):
    """Swap requests. `status` takes a comma-separated list; `staff_id` limits to
    requests involving that person plus open offers they could take."""
    return swaps.list_swaps(db, store_id, status, staff_id)


@app.post("/api/swaps", response_model=swaps.SwapOut, status_code=201)
def create_swap(data: swaps.SwapIn, db: Session = DB):
    return swaps.create_swap(db, data)


@app.post("/api/swaps/{swap_id}/take", response_model=swaps.SwapOut)
def take_swap(swap_id: int, data: swaps.ActorIn, db: Session = DB):
    return swaps.take_swap(db, swap_id, data.staff_id)


@app.post("/api/swaps/{swap_id}/cancel", response_model=swaps.SwapOut)
def cancel_swap(swap_id: int, data: swaps.ActorIn, db: Session = DB):
    return swaps.cancel_swap(db, swap_id, data.staff_id)


@app.post("/api/swaps/{swap_id}/approve", response_model=swaps.SwapOut)
def approve_swap(swap_id: int, data: swaps.DecisionIn | None = None, db: Session = DB):
    return swaps.approve_swap(db, swap_id, data.note if data else None)


@app.post("/api/swaps/{swap_id}/decline", response_model=swaps.SwapOut)
def decline_swap(swap_id: int, data: swaps.DecisionIn | None = None, db: Session = DB):
    return swaps.decline_swap(db, swap_id, data.note if data else None)


# Serve the built frontend (frontend/dist) at / when it exists, e.g. in Docker.
_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _dist.is_dir():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="frontend")
