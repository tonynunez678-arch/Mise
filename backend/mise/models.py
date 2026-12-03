"""Core domain models for Mise.

Time is modelled in whole hours. Days are 0 (Monday) through 6 (Sunday).
An hour slot `h` means the hour starting at h:00, so a shift with
start=8, end=12 covers the 8, 9, 10 and 11 o'clock slots.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, model_validator

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
WEEKEND = (5, 6)


class Skill(str, Enum):
    BARISTA = "barista"
    CASHIER = "cashier"
    KITCHEN = "kitchen"


class Window(BaseModel):
    """A time window on a given day (used for availability and preferences)."""

    day: int = Field(ge=0, le=6)
    start: int = Field(ge=0, le=24)
    end: int = Field(ge=0, le=24)

    @model_validator(mode="after")
    def _check_order(self) -> "Window":
        if self.end <= self.start:
            raise ValueError("window end must be after start")
        return self

    def contains(self, day: int, start: int, end: int) -> bool:
        return self.day == day and self.start <= start and end <= self.end


# Kept as a separate name because it reads better in staff profiles.
Availability = Window


class Staff(BaseModel):
    id: str
    name: str
    skills: set[Skill]
    hourly_wage: float = Field(gt=0)
    max_hours_per_week: int = Field(default=40, ge=0)
    availability: list[Window] = Field(default_factory=list)
    # Optional: windows this person would rather work. Empty = no preference.
    preferred: list[Window] = Field(default_factory=list)

    def is_available(self, day: int, start: int, end: int) -> bool:
        return any(a.contains(day, start, end) for a in self.availability)

    def prefers(self, day: int, start: int, end: int) -> bool:
        return not self.preferred or any(p.contains(day, start, end) for p in self.preferred)

    @property
    def is_barista(self) -> bool:
        return Skill.BARISTA in self.skills


class Rules(BaseModel):
    """Hard rules and solver settings. Defaults are reasonable for a small cafe."""

    open_hour: int = Field(default=7, ge=0, le=23)
    close_hour: int = Field(default=19, ge=1, le=24)
    min_shift_hours: int = 4
    max_shift_hours: int = 8
    min_rest_hours: int = 10
    # Shifts longer than this get an unpaid break (in hours) deducted from paid time.
    break_after_hours: int = 6
    break_length_hours: float = 0.5
    require_barista_every_hour: bool = True
    # Optional weekly labor budget in dollars (soft: going over is penalised).
    labor_budget: float | None = None
    solver_time_limit_s: float = 10.0
    solver_workers: int = Field(default=8, ge=1)
    # Reproducible results (same input -> same schedule), at some cost in speed.
    deterministic: bool = False

    # Soft-goal weights (higher = matters more). Units: roughly "dollars of labor".
    understaff_penalty: int = 1000
    overstaff_penalty: int = 40
    labor_cost_weight: int = 1
    preference_penalty: int = 15  # per shift outside someone's preferred windows
    fairness_penalty: int = 30  # per extra weekend/closing shift on the busiest person
    over_budget_penalty: int = 5  # per dollar over budget
    change_penalty: int = 200  # per shift changed vs. `previous` when re-solving

    @model_validator(mode="after")
    def _check_hours(self) -> "Rules":
        if self.close_hour <= self.open_hour:
            raise ValueError("close_hour must be after open_hour")
        if self.min_shift_hours > self.max_shift_hours:
            raise ValueError("min_shift_hours must be <= max_shift_hours")
        return self

    @property
    def open_hours(self) -> range:
        return range(self.open_hour, self.close_hour)


class Shift(BaseModel):
    staff_id: str
    day: int = Field(ge=0, le=6)
    start: int = Field(ge=0, le=24)
    end: int = Field(ge=0, le=24)
    paid_hours: float | None = None


class ScheduleRequest(BaseModel):
    staff: list[Staff]
    # demand[day][hour_index] = staff needed, where hour_index 0 == rules.open_hour.
    demand: list[list[int]]
    rules: Rules = Field(default_factory=Rules)
    # Optional forecast orders per hour (same shape as demand), used in explanations.
    forecast_orders: list[list[float]] | None = None
    # Optional forecast sales $ per hour (same shape), used for labor-% of sales.
    forecast_revenue: list[list[float]] | None = None
    # Re-solve mode: an existing schedule to change as little as possible.
    previous: list[Shift] | None = None

    @model_validator(mode="after")
    def _check_shapes(self) -> "ScheduleRequest":
        hours = self.rules.close_hour - self.rules.open_hour
        for name in ("demand", "forecast_orders", "forecast_revenue"):
            m = getattr(self, name)
            if m is not None and (len(m) != 7 or any(len(d) != hours for d in m)):
                raise ValueError(f"{name} must be 7 days x {hours} open hours")
        ids = [s.id for s in self.staff]
        if len(ids) != len(set(ids)):
            raise ValueError("staff ids must be unique")
        return self


class CoverageGap(BaseModel):
    day: int
    hour: int
    needed: int
    scheduled: int


class Violation(BaseModel):
    rule: str
    severity: str  # "error" = hard rule broken, "warning" = soft goal missed
    message: str
    staff_id: str | None = None
    day: int | None = None


class ScheduleResult(BaseModel):
    status: str
    shifts: list[Shift]
    labor_cost: float
    hours_by_staff: dict[str, float]
    understaffed_hours: int
    overstaffed_hours: int
    gaps: list[CoverageGap]
    # coverage[day][hour_index] = people scheduled
    coverage: list[list[int]] = Field(default_factory=list)
    labor_pct_of_sales: float | None = None
    explanations: list[str] = Field(default_factory=list)
    violations: list[Violation] = Field(default_factory=list)
    changed_shifts: int | None = None
    solve_time_s: float
