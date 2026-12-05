"""FastAPI app. Run with: uvicorn mise.api:app --reload"""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import repo
from .db import get_session, migrate, session_scope
from .evaluate import evaluate
from .explain import explain
from .fake_data import fake_request
from .models import ScheduleRequest, ScheduleResult, Shift
from .pipeline import cached_forecast, stores as dataset_stores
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
    orders: list[list[float]]
    revenue: list[list[float]]
    staff_needed: list[list[int]]


class EvaluateIn(BaseModel):
    request: ScheduleRequest
    shifts: list[Shift]


def _forecast(store_name: str, week_start: date | None, orders_per_staff: float = 20):
    try:
        return cached_forecast(store_name, week_start.isoformat() if week_start else None, orders_per_staff, 1)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


# ---------- health & stores ----------

@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/stores", response_model=list[repo.StoreOut])
def list_stores(db: Session = DB):
    return repo.list_stores(db)


@app.get("/api/stores/{store_id}/forecast", response_model=ForecastOut)
def forecast(store_id: int, week_start: date | None = None, orders_per_staff: float = 20, db: Session = DB):
    """Hourly orders, sales and staff needed for a Monday-Sunday week."""
    store = repo.get_store(db, store_id)
    fc = _forecast(store.name, week_start, orders_per_staff)
    return ForecastOut(**{**fc.__dict__, "week_start": fc.week_start.date().isoformat()})


@app.get("/api/stores/{store_id}/request", response_model=ScheduleRequest)
def store_request(store_id: int, week_start: date | None = None, orders_per_staff: float = 20, db: Session = DB):
    """A ready-to-solve request: this store's team plus forecast demand for the week."""
    store = repo.get_store(db, store_id)
    fc = _forecast(store.name, week_start, orders_per_staff)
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


# Serve the built frontend (frontend/dist) at / when it exists, e.g. in Docker.
_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _dist.is_dir():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="frontend")
