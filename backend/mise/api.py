"""FastAPI app. Run with: uvicorn mise.api:app --reload"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .evaluate import evaluate
from .explain import explain
from .fake_data import fake_request
from .models import ScheduleRequest, ScheduleResult, Shift
from .pipeline import cached_forecast, request_from_forecast, stores
from .solver import build_schedule

app = FastAPI(title="Mise", description="Everything in its place. Everyone on time.")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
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


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/stores")
def list_stores() -> list[dict]:
    return stores()


def _forecast(store: str, week_start: str | None, orders_per_staff: float, min_staff: int):
    try:
        return cached_forecast(store, week_start, orders_per_staff, min_staff)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.get("/api/forecast/{store}", response_model=ForecastOut)
def forecast(store: str, week_start: str | None = None, orders_per_staff: float = 20, min_staff: int = 1):
    """Hourly orders, sales and staff needed for a Monday-Sunday week."""
    fc = _forecast(store, week_start, orders_per_staff, min_staff)
    return ForecastOut(**{**fc.__dict__, "week_start": fc.week_start.date().isoformat()})


@app.get("/api/demo/request", response_model=ScheduleRequest)
def demo_request(
    store: str | None = None,
    week_start: str | None = None,
    n_staff: int = 12,
    seed: int = 0,
    orders_per_staff: float = 20,
) -> ScheduleRequest:
    """A ready-to-solve request. With `store`, demand comes from the real forecast;
    without it, a generated cafe is used. Staff are always generated."""
    if store is None:
        return fake_request(n_staff, seed)
    fc = _forecast(store, week_start, orders_per_staff, 1)
    return request_from_forecast(fc, n_staff=n_staff, seed=seed)


@app.post("/api/schedule", response_model=ScheduleResult)
def schedule(req: ScheduleRequest) -> ScheduleResult:
    """Build the best schedule for this request."""
    return build_schedule(req)


@app.post("/api/evaluate", response_model=ScheduleResult)
def evaluate_schedule(body: EvaluateIn) -> ScheduleResult:
    """Check a hand-edited schedule: rule violations, cost and coverage."""
    result = evaluate(body.request, body.shifts)
    result.explanations = explain(body.request, result)
    return result


# Serve the built frontend (frontend/dist) at / when it exists, e.g. in Docker.
_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _dist.is_dir():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="frontend")
