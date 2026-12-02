"""FastAPI app. Run with: uvicorn mise.api:app --reload"""

from fastapi import FastAPI

from .fake_data import fake_request
from .models import ScheduleRequest, ScheduleResult
from .solver import build_schedule

app = FastAPI(title="Mise", description="Everything in its place. Everyone on time.")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/demo/request", response_model=ScheduleRequest)
def demo_request(n_staff: int = 10, seed: int = 0) -> ScheduleRequest:
    """A fake cafe you can feed straight into POST /schedule."""
    return fake_request(n_staff, seed)


@app.post("/schedule", response_model=ScheduleResult)
def schedule(req: ScheduleRequest) -> ScheduleResult:
    return build_schedule(req)
